{
    "name": "Noel's Pharmacy POS Drawer",
    "summary": "Open the cash drawer from POS with signed QZ Tray requests",
    "version": "19.0.1.0.0",
    "category": "Sales/Point of Sale",
    "author": "Spxcorp Limited",
    "license": "LGPL-3",
    "depends": ["point_of_sale"],
    "external_dependencies": {"python": ["cryptography"]},
    "assets": {
        "point_of_sale._assets_pos": [
            "noels_pos_drawer/static/src/pos/drawer_bridge.js",
            "noels_pos_drawer/static/src/pos/qz_signing.js",
            "noels_pos_drawer/static/src/pos/drawer.js",
            "noels_pos_drawer/static/src/pos/drawer.xml",
        ],
    },
    "installable": True,
}
