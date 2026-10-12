try:
    from .fantiadl import cli
except ImportError:
    from fantiadl.fantiadl import cli

if __name__ == "__main__":
    cli()