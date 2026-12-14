"""Verify the disk result before applying MO2's virtual-parent correction."""
if __package__:
    from .verify import main
else:
    from verify import main

if __name__=='__main__':main(raw=True)
