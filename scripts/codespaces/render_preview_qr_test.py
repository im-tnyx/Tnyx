"""URL admission tests; actual SVG rendering is verified separately with pinned qrcode."""
import unittest
from render_preview_qr import preview_url


class QrTests(unittest.TestCase):
    def test_only_running_managed_session_can_be_rendered(self):
        value = 'exp://fixture.exp.direct'
        self.assertEqual(preview_url(dict(status='RUNNING', previewUrl=value)), value)
        for url in ('https://fixture.exp.direct', 'exp://evil.example', 'exp://user@fixture.exp.direct',
                    value+'?token=x', value+'/private', value+':8084', value+'#hidden'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                preview_url(dict(status='RUNNING', previewUrl=url))
        with self.assertRaises(ValueError):preview_url(dict(status='STOPPED', previewUrl=value))
