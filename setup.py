import os
import setuptools

here = os.path.abspath(os.path.dirname(__file__))

with open(os.path.join(here, "README.md"), "r", encoding="utf-8") as description_file:
    long_description = description_file.read()

with open(os.path.join(here, "requirements.txt"), "r", encoding="utf-8") as requirements_file:
    requirements = [r.strip() for r in requirements_file.read().splitlines() if r.strip()]

main_ns = {}
with open(os.path.join(here, "fantiadl", "__version__.py"), encoding="utf-8") as version_file:
    exec(version_file.read(), main_ns)

setuptools.setup(
    name="fantiadl-next",
    version=main_ns["__version__"],
    description="Resilient, modular Fantia downloader with parallel transfers, 429 backoff retries, resumable .part downloads, and SQLite ledger.",
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="jiozhaoyue",
    url="https://github.com/jiozhaoyue/fantiadl-next",
    packages=["fantiadl"],
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Topic :: Internet :: WWW/HTTP",
    ],
    license="MIT",
    install_requires=requirements,
    entry_points={
        "console_scripts": [
            "fantiadl-next=fantiadl.fantiadl:cli",
            "fantiadl=fantiadl.fantiadl:cli",
        ]
    },
    python_requires=">=3.8",
)
