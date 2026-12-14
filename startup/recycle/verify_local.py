"""Require the 0.1.2 integrations and an active supported route in every run."""
if __package__:
    from .verify import main
else:
    from verify import main

if __name__=='__main__':main(local=True)
