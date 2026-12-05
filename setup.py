from setuptools import setup

setup(
    name="upmp",
    version="2.4.0",
    packages=["UPMP"],
    python_requires=">=3.9",
    entry_points={"console_scripts": [
        "upmp-map=UPMP.flow_cli:main",
        "upmp-scan=UPMP.project_scan:main",
        "upmp=UPMP.cli:main",
        "river=UPMP.cli:river_main",
    ]},
)

