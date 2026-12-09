import base64
from io import BytesIO

from PIL import Image

from odoo.tests.common import TransactionCase


class TestOrderPhotos(TransactionCase):
    def test_product_images_follow_product_selection(self):
        buffer = BytesIO()
        Image.new("RGB", (16, 16), "red").save(buffer, "PNG")
        pictured, plain = self.env["product.product"].create([
            {"name": "With photo", "image_1920": base64.b64encode(buffer.getvalue())},
            {"name": "Without photo"},
        ])
        self.assertTrue(pictured.image_256)
        self.assertFalse(plain.image_256)
        for model in (
            "sale.order.line", "purchase.order.line",
            "pharmacy.prescription.line", "pharmacy.dispensing.line",
            "pharmacy.dispensing.prepare.wizard.line",
        ):
            with self.subTest(model=model):
                line = self.env[model].new({})
                field = line._fields["noels_order_photo"]
                self.assertTrue(field.readonly)
                self.assertFalse(field.store)
                self.assertFalse(line.noels_order_photo)
                line.product_id = pictured
                self.assertEqual(line.noels_order_photo, pictured.image_256)
                line.product_id = plain
                self.assertFalse(line.noels_order_photo)
