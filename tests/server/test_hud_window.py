# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
import ctypes
from ctypes import wintypes
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from ultron.server import hud_window as hud


class HudWindowTests(unittest.TestCase):
    def test_detects_displaced_compositor_despite_full_size_outer_window(self):
        self.assertTrue(hud.surface_needs_alignment((1230,550,3150,1750),(0,0),(1920,1200)))
        self.assertFalse(hud.surface_needs_alignment((0,0,1920,1200),(0,0),(1920,1200)))

    def test_surface_alignment_uses_client_origin_on_scaled_or_negative_monitors(self):
        self.assertFalse(hud.surface_needs_alignment((-1912,20,-8,1100),(-1912,20),(1904,1080)))
        self.assertTrue(hud.surface_needs_alignment((-1920,20,-16,1100),(-1912,20),(1904,1080)))

    def test_fullscreen_uses_monitor_physical_bounds_at_every_scale(self):
        for dpi in [96,120,144,192]:
            self.assertEqual(hud.bounds((0,0,1920,1200),False,dpi),(0,0,1920,1200))

    def test_widget_fits_inside_work_area_at_every_scale(self):
        for rect in [(0,0,1920,1140),(-1920,0,0,1080),(0,0,800,560)]:
            for dpi in [96,120,144,192]:
                x,y,width,height=hud.bounds(rect,True,dpi)
                self.assertGreaterEqual(x,rect[0]); self.assertGreaterEqual(y,rect[1])
                self.assertLessEqual(x+width,rect[2]); self.assertLessEqual(y+height,rect[3])
                self.assertGreater(width,0); self.assertGreater(height,0)

    def test_negative_monitor_coordinates_are_preserved(self):
        self.assertEqual(hud.bounds((-1920,-200,0,880),False),(-1920,-200,1920,1080))

    def test_bad_monitor_is_rejected(self):
        with self.assertRaises(ValueError):hud.bounds((0,0,0,0),True)

    def test_late_requests_cannot_override_the_latest_mode(self):
        with patch.object(hud,'LATEST',(0.0,0)),patch.object(hud,'resize',return_value={'native':True}) as resize:
            hud.apply(True,100,1); hud.apply(False,100,3)
            self.assertTrue(hud.apply(True,100,2)['stale'])
            self.assertEqual(resize.call_count,2)
            self.assertEqual(resize.call_args.args,(False,))

    def test_old_page_cannot_override_new_page(self):
        with patch.object(hud,'LATEST',(0.0,0)),patch.object(hud,'resize',return_value={'native':True}) as resize:
            hud.apply(False,200,1)
            self.assertTrue(hud.apply(True,100,999)['stale'])
            self.assertEqual(resize.call_count,1)

    def test_old_cached_clients_cannot_shrink_native_window(self):
        with patch.object(hud,'resize') as resize:
            for epoch, revision in [(None,None),(float('nan'),1),(-1,2),(True,2),(100,False)]:
                self.assertFalse(hud.apply(True,epoch,revision)['native'])
        resize.assert_not_called()

    def test_fullscreen_recovery_is_always_available(self):
        with patch.object(hud,'LATEST',(100.0,20)),patch.object(hud,'resize',return_value={'native':True}) as resize:
            self.assertTrue(hud.apply(False)['native'])
        resize.assert_called_once_with(False)

    def test_thread_dpi_context_restores_even_on_error(self):
        setter=Mock(return_value=123)
        user=SimpleNamespace(SetThreadDpiAwarenessContext=setter)
        with self.assertRaises(RuntimeError):
            with hud.dpi_context(user,ctypes,wintypes):raise RuntimeError('test')
        self.assertEqual(setter.call_count,2)
        self.assertEqual(setter.call_args.args,(123,))


if __name__=='__main__':unittest.main(verbosity=2)
