from setuptools import setup, find_packages

setup(
    name="automated-trading-mt5",
    version="1.0.0",
    description="Automated trading bot with adaptive strategy selection via MT5",
    packages=find_packages(),
    python_requires=">=3.10",
    install_requires=[
        "pandas>=2.0.0",
        "numpy>=1.24.0",
        "ta>=0.11.0",
        "rich>=13.0.0",
        "typer>=0.9.0",
        "python-dotenv>=1.0.0",
        "schedule>=1.2.0",
        "pydantic>=2.0.0",
        "requests>=2.31.0",
    ],
    entry_points={
        "console_scripts": [
            "trading-bot=trading_app.main:app",
        ]
    },
)
