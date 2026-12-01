{
    "name": "Oteny Base",
    "version": "19.0.1.1",
    "summary": "Shared Oteny base menus and webclient ergonomics.",
    "description": """
A small module that the Oteny modules depend on. It holds the shared "Oteny"
section under Settings › Technical and base-level webclient ergonomics shared
across Oteny projects.
""",
    "author": "Oteny",
    "website": "https://oteny.com",
    "license": "LGPL-3",
    "category": "Hidden",
    "depends": ["base", "web"],
    "data": [
        "views/oteny_base_menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "oteny_base/static/src/**/*",
        ],
        "web.assets_unit_tests": [
            "oteny_base/static/tests/**/*",
        ],
    },
    "installable": True,
    "application": False,
}
