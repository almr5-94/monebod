from setuptools import find_packages, setup

setup(
    name="monebod",
    version="0.2.0",
    description="Monebod — AI-Orchestrated Omnimedia, 3D, Print, Web & Mobile Production Platform",
    packages=find_packages(
        include=["cli*", "lib*", "mcp_server*", "backlot*", "tools*", "schemas*", "maison*", "integrations*"]
    ),
    python_requires=">=3.10",
    install_requires=[
        "pyyaml>=6.0",
        "pydantic>=2.0",
        "jsonschema>=4.20",
        "python-dotenv>=1.0",
        "Pillow>=10.0",
        "numpy>=1.24",
        "requests>=2.31",
        "google-auth>=2.0",
        "google-genai>=1.0.0",
        "openai>=2.44.0",
        "fastapi>=0.110",
        "uvicorn>=0.29",
        "watchfiles>=0.21",
        "typesafe-sdk>=0.7.0",
        "fonttools>=4.50",
        "pdfplumber>=0.11",
        "imagehash>=4.3",
        "mcp>=1.2",
        "typer>=0.12",
    ],
    entry_points={
        "console_scripts": [
            "monebod=cli.monebod:main",
            "mb=cli.monebod:main",
            "om=cli.monebod:main",
            "monebod-mcp=mcp_server.monebod_mcp:main",
            "openmontage-mcp=mcp_server.monebod_mcp:main",
        ]
    },
)
