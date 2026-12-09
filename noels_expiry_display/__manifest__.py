{
    "name": "Noel's Expiry Display",
    "summary": "Show current batch expiry dates in Inventory and under POS prices",
    "version": "19.0.1.0.0",
    "license": "LGPL-3",
    "author": "Spxcorp Limited",
    "depends": ["noels_pos_batch"],
    "data": ["inventory.xml"],
    "assets": {"point_of_sale._assets_pos": [
        "noels_expiry_display/static/src/expiry.js",
        "noels_expiry_display/static/src/expiry.xml",
    ]},
    "installable": True,
}
