{
    "name": "Noel's Product Markup",
    "summary": "Show markup on cost while editing the product's sales price or cost",
    "version": "19.0.1.0.0",
    "author": "Spxcorp Limited",
    "category": "Inventory/Inventory",
    "license": "LGPL-3",
    "depends": ["product", "web"],
    "data": ["product_views.xml"],
    "assets": {
        "web.assets_backend": [
            "noels_product_markup/static/src/markup.js",
            "noels_product_markup/static/src/markup.xml",
        ],
    },
    "installable": True,
}
