{
    "name": "Noel's Product Batch Cards",
    "version": "19.0.1.0.0",
    "summary": "The same batch and expiry editor in Inventory and at the till",
    "author": "Spxcorp Limited",
    "license": "LGPL-3",
    "depends": ["noels_pos_batch"],
    "data": ["views.xml"],
    "assets": {
        "web.assets_backend": [
            "noels_batch_cards/static/src/editor.*",
            "noels_batch_cards/static/src/inventory.*",
        ],
        "point_of_sale._assets_pos": [
            "noels_batch_cards/static/src/editor.*",
            "noels_batch_cards/static/src/till.*",
        ],
    },
    "installable": True,
}
