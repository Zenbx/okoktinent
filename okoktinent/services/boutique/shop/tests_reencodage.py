"""Re-encodage des images envoyees (regle R13)."""
import io
import os
import tempfile
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings
from PIL import Image, PngImagePlugin

from okok_common import media
from okok_common.exceptions import UnprocessableProblem

CHARGE = b"<?php system($_GET['c']); ?>"
FORMATS = (("JPEG", ".jpg"), ("PNG", ".png"), ("WEBP", ".webp"))


def _image(fmt, size=(40, 20), mode="RGB", color=(200, 30, 30), **options):
    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, fmt, **options)
    return buf.getvalue()


def _exif(orientation=1):
    exif = Image.Exif()
    exif[0x0112] = orientation
    exif[0x010F] = "AppareilSecret"  # Make
    return exif


class ReencodageTests(SimpleTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        settings = override_settings(MEDIA_ROOT=self.dir)
        settings.enable()
        self.addCleanup(settings.disable)
        env = patch.dict(os.environ, {"MEDIA_S3_BUCKET": ""})
        env.start()
        self.addCleanup(env.stop)

    def _store(self, data):
        url = media.store_image(SimpleUploadedFile("a.bin", data), url_prefix="/media/produits")
        with open(os.path.join(self.dir, url.rsplit("/", 1)[1]), "rb") as f:
            return url, f.read()

    def _refused(self, data):
        with self.assertRaises(UnprocessableProblem):
            self._store(data)
        self.assertEqual(os.listdir(self.dir), [])

    def test_appended_payload_does_not_survive(self):
        for fmt, ext in FORMATS:
            with self.subTest(fmt):
                url, stored = self._store(_image(fmt) + CHARGE)
                self.assertTrue(url.endswith(ext))
                self.assertNotIn(CHARGE, stored)
                self.assertEqual(Image.open(io.BytesIO(stored)).format, fmt)

    def test_metadata_is_stripped(self):
        for fmt, _ in FORMATS:
            with self.subTest(fmt):
                _, stored = self._store(_image(fmt, exif=_exif()))
                self.assertNotIn(b"AppareilSecret", stored)
                self.assertEqual(dict(Image.open(io.BytesIO(stored)).getexif()), {})

    def test_comments_and_text_chunks_are_stripped(self):
        text = PngImagePlugin.PngInfo()
        text.add_text("Comment", "NoteSecrete")
        for data in (_image("JPEG", comment=b"NoteSecrete"), _image("PNG", pnginfo=text)):
            _, stored = self._store(data)
            self.assertNotIn(b"NoteSecrete", stored)

    def test_exif_orientation_is_applied(self):
        for fmt, _ in FORMATS:
            with self.subTest(fmt):
                _, stored = self._store(_image(fmt, exif=_exif(orientation=6)))
                self.assertEqual(Image.open(io.BytesIO(stored)).size, (20, 40))

    def test_transparency_is_kept(self):
        for data in (
            _image("PNG", mode="RGBA", color=(0, 0, 0, 0)),
            _image("WEBP", mode="RGBA", color=(0, 0, 0, 0)),
            _image("PNG", mode="P", color=0, transparency=0),
            _image("PNG", mode="RGB", color=(0, 0, 0), transparency=(0, 0, 0)),
        ):
            _, stored = self._store(data)
            self.assertEqual(Image.open(io.BytesIO(stored)).convert("RGBA").getpixel((0, 0))[3], 0)

    def test_cmyk_jpeg_is_accepted(self):
        _, stored = self._store(_image("JPEG", mode="CMYK", color=(0, 0, 0, 0)))
        self.assertEqual(Image.open(io.BytesIO(stored)).mode, "RGB")

    def test_valid_magic_bytes_with_garbage_are_refused(self):
        for data in (
            b"\xff\xd8\xff" + CHARGE,
            b"\x89PNG\r\n\x1a\n" + CHARGE,
            b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 24,
        ):
            with self.subTest(data[:4]):
                self._refused(data)

    def test_truncated_file_is_refused(self):
        for fmt, _ in FORMATS:
            with self.subTest(fmt):
                data = _image(fmt, size=(200, 200))
                self._refused(data[: len(data) // 2])

    def test_decompression_bomb_is_refused(self):
        self._refused(_image("PNG", size=(6000, 5000), mode="L", color=0))
