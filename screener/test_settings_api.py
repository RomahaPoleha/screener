from django.test import TestCase, override_settings
from django.contrib.auth.models import User
from .models import UserChartSettings
import json


@override_settings(RATELIMIT_ENABLE=False)
class ChartSettingsAPITest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('settingsuser', 'settings@example.invalid', 'Test-Pass-90743')
        self.client.login(username='settingsuser', password='Test-Pass-90743')

    def test_get_default_settings(self):
        """GET should return empty/default settings for a new user"""
        response = self.client.get('/api/chart-settings/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn('settings', data)

    def test_post_and_get_settings(self):
        """POST should save settings, GET should return them"""
        settings_payload = {
            'display': {
                'volumeHistogram': True,
                'showGrid': False,
                'colorGrid': '#1a1d24',
                'drawingTools': True,
            },
            'colors': {
                'candleUp': '#00c087',
                'candleDown': '#ff4d4f',
                'chartBg': '#0b0d12',
                'volumeUp': '#00c087',
                'volumeDown': '#ff4d4f',
            },
            'tools': {
                'vline': {'color': '#3b82f6', 'lineStyle': 'dashed', 'thickness': 4, 'opacity': 70},
                'hline': {'color': '#3b82f6', 'lineStyle': 'dashed', 'thickness': 1, 'opacity': 70},
            },
            'menu': {'tradesBtn': True, 'densitiesBtn': True},
            'recon': {'enabled': True, 'minVolumes': {'binance': {'spot': 10000, 'futures': 50000}}},
            'scalp': {'minVolumes': {'binance': {'enabled': True, 'minVolumeFutures': 200000, 'minVolumeSpot': 100000}}},
            'alerts': {
                'impulse': {'enabled': False, 'window': 60, 'threshold': 3, 'volume': 0.5},
                'hourly': {'enabled': False, 'volume': 0.5},
            },
        }

        response = self.client.post(
            '/api/chart-settings/',
            data=settings_payload,
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data.get('ok'))

        # GET should return the same settings
        response = self.client.get('/api/chart-settings/')
        self.assertEqual(response.status_code, 200)
        saved = response.json()
        self.assertEqual(saved['settings']['display']['volumeHistogram'], True)
        self.assertEqual(saved['settings']['display']['showGrid'], False)
        self.assertEqual(saved['settings']['tools']['vline']['color'], '#3b82f6')
        self.assertEqual(saved['settings']['tools']['vline']['thickness'], 4)
        self.assertEqual(saved['settings']['recon']['minVolumes']['binance']['spot'], 10000)
        self.assertEqual(saved['settings']['recon']['minVolumes']['binance']['futures'], 50000)
        self.assertEqual(saved['settings']['scalp']['minVolumes']['binance']['minVolumeFutures'], 200000)
        self.assertEqual(saved['settings']['scalp']['minVolumes']['binance']['minVolumeSpot'], 100000)

        # Verify persisted in DB
        obj = UserChartSettings.objects.get(user=self.user)
        self.assertEqual(obj.settings['colors']['candleUp'], '#00c087')
        self.assertEqual(obj.settings['colors']['chartBg'], '#0b0d12')

    def test_unauthenticated_access(self):
        """Unauthenticated user should be redirected (login required)"""
        self.client.logout()
        response = self.client.get('/api/chart-settings/')
        self.assertEqual(response.status_code, 302)  # redirect to login

    def test_invalid_json(self):
        """POST with invalid JSON should return 400"""
        response = self.client.post(
            '/api/chart-settings/',
            data='not json',
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)


@override_settings(RATELIMIT_ENABLE=False)
class ReconScalpSettingsTest(TestCase):
    """Tests for Recon and Scalp settings save/load"""
    def setUp(self):
        self.user = User.objects.create_user('reconuser', 'recon@example.invalid', 'Test-Pass-90743')
        self.client.login(username='reconuser', password='Test-Pass-90743')

    def test_recon_settings_save_load(self):
        """Recon min volumes should be saved and loaded correctly"""
        payload = {
            'recon': {
                'enabled': False,
                'minVolumes': {
                    'binance': {'spot': 15000, 'futures': 60000},
                    'bybit': {'spot': 20000, 'futures': 70000},
                    'binance_alpha': {'spot': 2000, 'futures': 0},
                }
            }
        }
        resp = self.client.post('/api/chart-settings/', data=payload, content_type='application/json')
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json().get('ok'))

        # Load and verify
        resp = self.client.get('/api/chart-settings/')
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['settings']['recon']['enabled'], False)
        self.assertEqual(data['settings']['recon']['minVolumes']['binance']['spot'], 15000)
        self.assertEqual(data['settings']['recon']['minVolumes']['binance']['futures'], 60000)
        self.assertEqual(data['settings']['recon']['minVolumes']['binance_alpha']['spot'], 2000)

    def test_scalp_settings_save_load(self):
        """Scalp min volumes should be saved and loaded correctly"""
        payload = {
            'scalp': {
                'minVolumes': {
                    'binance': {
                        'enabled': True,
                        'markets': {'futures': True, 'spot': False},
                        'minVolumeFutures': 300000,
                        'minVolumeSpot': 150000,
                    },
                    'bybit': {
                        'enabled': False,
                        'markets': {'futures': False, 'spot': True},
                        'minVolumeFutures': 250000,
                        'minVolumeSpot': 120000,
                    },
                }
            }
        }
        resp = self.client.post('/api/chart-settings/', data=payload, content_type='application/json')
        self.assertEqual(resp.status_code, 200)

        resp = self.client.get('/api/chart-settings/')
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data['settings']['scalp']['minVolumes']['binance']['enabled'])
        self.assertEqual(data['settings']['scalp']['minVolumes']['binance']['minVolumeFutures'], 300000)
        self.assertEqual(data['settings']['scalp']['minVolumes']['binance']['minVolumeSpot'], 150000)
        self.assertFalse(data['settings']['scalp']['minVolumes']['bybit']['enabled'])
        self.assertTrue(data['settings']['scalp']['minVolumes']['bybit']['markets']['spot'])

    def test_recon_scalp_persist_in_db(self):
        """Recon and Scalp settings should persist in database"""
        payload = {
            'recon': {'enabled': False, 'minVolumes': {'binance': {'spot': 9999, 'futures': 8888}}},
            'scalp': {'minVolumes': {'binance': {'enabled': True, 'minVolumeFutures': 7777, 'minVolumeSpot': 6666}}},
        }
        self.client.post('/api/chart-settings/', data=payload, content_type='application/json')

        # Verify directly in DB
        obj = UserChartSettings.objects.get(user=self.user)
        self.assertEqual(obj.settings['recon']['minVolumes']['binance']['spot'], 9999)
        self.assertEqual(obj.settings['recon']['minVolumes']['binance']['futures'], 8888)
        self.assertEqual(obj.settings['scalp']['minVolumes']['binance']['minVolumeFutures'], 7777)
        self.assertEqual(obj.settings['scalp']['minVolumes']['binance']['minVolumeSpot'], 6666)

    def test_recon_scalp_merge_with_existing(self):
        """Saving recon/scalp should not overwrite other settings"""
        # Save all settings together (as applySettings does)
        self.client.post('/api/chart-settings/', data={
            'display': {'volumeHistogram': True, 'showGrid': True},
            'recon': {'enabled': False, 'minVolumes': {'binance': {'spot': 5000, 'futures': 50000}}},
        }, content_type='application/json')

        # Verify both are present
        resp = self.client.get('/api/chart-settings/')
        data = resp.json()
        self.assertTrue(data['settings']['display']['volumeHistogram'])
        self.assertEqual(data['settings']['recon']['minVolumes']['binance']['spot'], 5000)


@override_settings(RATELIMIT_ENABLE=False)
class AlertSettingsTest(TestCase):
    """Tests for Alert/Impulse settings save/load"""
    def setUp(self):
        self.user = User.objects.create_user('alertuser', 'alert@example.invalid', 'Test-Pass-90743')
        self.client.login(username='alertuser', password='Test-Pass-90743')

    def test_impulse_settings_save_load(self):
        """Impulse settings should be saved and loaded correctly"""
        payload = {
            'alerts': {
                'impulse': {
                    'enabled': True,
                    'window': 300,
                    'threshold': 5,
                    'volume': 0.8,
                },
                'hourly': {
                    'enabled': True,
                    'volume': 0.6,
                },
            }
        }
        resp = self.client.post('/api/chart-settings/', data=payload, content_type='application/json')
        self.assertEqual(resp.status_code, 200)

        resp = self.client.get('/api/chart-settings/')
        data = resp.json()
        self.assertTrue(data['settings']['alerts']['impulse']['enabled'])
        self.assertEqual(data['settings']['alerts']['impulse']['window'], 300)
        self.assertEqual(data['settings']['alerts']['impulse']['threshold'], 5)
        self.assertEqual(data['settings']['alerts']['impulse']['volume'], 0.8)
        self.assertTrue(data['settings']['alerts']['hourly']['enabled'])
        self.assertEqual(data['settings']['alerts']['hourly']['volume'], 0.6)

    def test_impulse_disabled_save_load(self):
        """Disabled impulse settings should persist"""
        payload = {
            'alerts': {
                'impulse': {'enabled': False, 'window': 60, 'threshold': 3, 'volume': 0.5},
                'hourly': {'enabled': False, 'volume': 0.5},
            }
        }
        self.client.post('/api/chart-settings/', data=payload, content_type='application/json')

        resp = self.client.get('/api/chart-settings/')
        data = resp.json()
        self.assertFalse(data['settings']['alerts']['impulse']['enabled'])
        self.assertFalse(data['settings']['alerts']['hourly']['enabled'])


@override_settings(RATELIMIT_ENABLE=False)
class TigerSettingsTest(TestCase):
    """Tests for Tiger integration settings save/load"""
    def setUp(self):
        self.user = User.objects.create_user('tigeruser', 'tiger@example.invalid', 'Test-Pass-90743')
        self.client.login(username='tigeruser', password='Test-Pass-90743')

    def test_tiger_settings_save_load(self):
        """Tiger settings should be saved and loaded correctly"""
        payload = {
            'tiger': {
                'enabled': False,
                'autoLink': True,
                'autoLinkGroups': ['A', 'B', 'C'],
                'manualLinkGroup': 'D',
                'groupCooldown': 120,
            }
        }
        resp = self.client.post('/api/chart-settings/', data=payload, content_type='application/json')
        self.assertEqual(resp.status_code, 200)

        resp = self.client.get('/api/chart-settings/')
        data = resp.json()
        self.assertFalse(data['settings']['tiger']['enabled'])
        self.assertTrue(data['settings']['tiger']['autoLink'])
        self.assertEqual(data['settings']['tiger']['autoLinkGroups'], ['A', 'B', 'C'])
        self.assertEqual(data['settings']['tiger']['manualLinkGroup'], 'D')
        self.assertEqual(data['settings']['tiger']['groupCooldown'], 120)


@override_settings(RATELIMIT_ENABLE=False)
class MenuAndDisplaySettingsTest(TestCase):
    """Tests for Menu and Display settings save/load"""
    def setUp(self):
        self.user = User.objects.create_user('menuuser', 'menu@example.invalid', 'Test-Pass-90743')
        self.client.login(username='menuuser', password='Test-Pass-90743')

    def test_menu_settings_save_load(self):
        """Menu button visibility should be saved and loaded"""
        payload = {
            'menu': {'tradesBtn': False, 'densitiesBtn': False},
        }
        self.client.post('/api/chart-settings/', data=payload, content_type='application/json')

        resp = self.client.get('/api/chart-settings/')
        data = resp.json()
        self.assertFalse(data['settings']['menu']['tradesBtn'])
        self.assertFalse(data['settings']['menu']['densitiesBtn'])

    def test_display_settings_save_load(self):
        """Display settings should be saved and loaded"""
        payload = {
            'display': {
                'volumeHistogram': False,
                'showGrid': False,
                'colorGrid': '#ff0000',
                'drawingTools': False,
            },
        }
        self.client.post('/api/chart-settings/', data=payload, content_type='application/json')

        resp = self.client.get('/api/chart-settings/')
        data = resp.json()
        self.assertFalse(data['settings']['display']['volumeHistogram'])
        self.assertFalse(data['settings']['display']['showGrid'])
        self.assertEqual(data['settings']['display']['colorGrid'], '#ff0000')
        self.assertFalse(data['settings']['display']['drawingTools'])

    def test_color_groups_save_load(self):
        """Color groups should be saved and loaded"""
        payload = {
            'colorGroups': {'red': 'Красный', 'green': 'Зелёный', 'blue': 'Синий', 'yellow': 'Жёлтый'},
        }
        self.client.post('/api/chart-settings/', data=payload, content_type='application/json')

        resp = self.client.get('/api/chart-settings/')
        data = resp.json()
        self.assertEqual(data['settings']['colorGroups']['red'], 'Красный')
        self.assertEqual(data['settings']['colorGroups']['blue'], 'Синий')

    def test_tool_styles_save_load(self):
        """Tool styles should be saved and loaded"""
        payload = {
            'tools': {
                'trend': {'color': '#ffa800', 'lineStyle': 'solid', 'thickness': 2, 'opacity': 100},
                'vline': {'color': '#ff0000', 'lineStyle': 'dotted', 'thickness': 3, 'opacity': 50},
            },
        }
        self.client.post('/api/chart-settings/', data=payload, content_type='application/json')

        resp = self.client.get('/api/chart-settings/')
        data = resp.json()
        self.assertEqual(data['settings']['tools']['trend']['color'], '#ffa800')
        self.assertEqual(data['settings']['tools']['vline']['color'], '#ff0000')
        self.assertEqual(data['settings']['tools']['vline']['lineStyle'], 'dotted')
        self.assertEqual(data['settings']['tools']['vline']['thickness'], 3)
        self.assertEqual(data['settings']['tools']['vline']['opacity'], 50)

    def test_colors_save_load(self):
        """Chart colors should be saved and loaded"""
        payload = {
            'colors': {
                'candleUp': '#123456',
                'candleDown': '#654321',
                'chartBg': '#000000',
                'volumeUp': '#abcdef',
                'volumeDown': '#fedcba',
            },
        }
        self.client.post('/api/chart-settings/', data=payload, content_type='application/json')

        resp = self.client.get('/api/chart-settings/')
        data = resp.json()
        self.assertEqual(data['settings']['colors']['candleUp'], '#123456')
        self.assertEqual(data['settings']['colors']['chartBg'], '#000000')
        self.assertEqual(data['settings']['colors']['volumeDown'], '#fedcba')


@override_settings(RATELIMIT_ENABLE=False)
class ChartSettingsPersistenceTest(TestCase):
    """Tests for settings persistence across sessions"""
    def test_settings_persist_for_user(self):
        """Settings should persist in DB for a user"""
        user = User.objects.create_user('persistuser', 'persist@example.invalid', 'Test-Pass-90743')
        client = self.client
        client.login(username='persistuser', password='Test-Pass-90743')

        # Save settings
        client.post('/api/chart-settings/', data={
            'display': {'volumeHistogram': False},
            'recon': {'enabled': False, 'minVolumes': {'binance': {'spot': 7777}}},
        }, content_type='application/json')

        # Verify in DB
        obj = UserChartSettings.objects.get(user=user)
        self.assertFalse(obj.settings['display']['volumeHistogram'])
        self.assertEqual(obj.settings['recon']['minVolumes']['binance']['spot'], 7777)

    def test_different_users_have_separate_settings(self):
        """Different users should have separate settings"""
        user1 = User.objects.create_user('user1', 'user1@example.invalid', 'Test-Pass-90743')
        user2 = User.objects.create_user('user2', 'user2@example.invalid', 'Test-Pass-90743')

        # Save different settings for each user
        c1 = self.client
        c1.login(username='user1', password='Test-Pass-90743')
        c1.post('/api/chart-settings/', data={
            'display': {'volumeHistogram': True},
        }, content_type='application/json')

        c2 = self.client
        c2.login(username='user2', password='Test-Pass-90743')
        c2.post('/api/chart-settings/', data={
            'display': {'volumeHistogram': False},
        }, content_type='application/json')

        # Verify
        obj1 = UserChartSettings.objects.get(user=user1)
        obj2 = UserChartSettings.objects.get(user=user2)
        self.assertTrue(obj1.settings['display']['volumeHistogram'])
        self.assertFalse(obj2.settings['display']['volumeHistogram'])