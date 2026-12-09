{
    "name": "Noel's Product Batch Cards",
    "version": "19.0.1.0.1",
    "summary": "Manage batches and expiry dates on Inventory product forms",
    "author": "Spxcorp Limited",
    "license": "LGPL-3",
    "depends": ["noels_pos_batch"],
    "data": ["views.xml"],
    "assets": {
        "web.assets_backend": [
            "noels_batch_cards/static/src/editor.*",
            "noels_batch_cards/static/src/inventory.*",
        ],
    },
    "installable": True,
}
