{
    "name": "Noel's POS Batch Selection",
    "summary": "Match retail packs to pharmacy expiry records without creating stock lots",
    "version": "19.0.1.0.0",
    "author": "Spxcorp Limited",
    "license": "LGPL-3",
    "depends": ["noels_pharmacy"],
    "data": ["views.xml"],
    "assets": {"point_of_sale._assets_pos": [
        "noels_pos_batch/static/src/batch.js",
        "noels_pos_batch/static/src/batch.xml",
    ]},
    "installable": True,
}
