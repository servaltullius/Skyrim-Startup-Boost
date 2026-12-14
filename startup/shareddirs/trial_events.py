"""Select an already reserved trial directory. This function is embedded into the two loggers."""

def startup_observation_dir(state):
    import re,stat
    root=state/'attempts'
    label=root/'current'
    def verified(p,check):
        entry=p.lstat()
        if getattr(entry,'st_file_attributes',0)&0x400 or not check(entry.st_mode):
            raise ValueError('unexpected diagnostic path')
    verified(root,stat.S_ISDIR)
    verified(label,stat.S_ISREG)
    if label.stat().st_size>12:raise ValueError('long launch id')
    tag=label.read_text('ascii')
    if not re.fullmatch('[AB][1-9][0-9]{0,8}',tag):raise ValueError('unexpected launch id')
    target=root/tag
    verified(target,stat.S_ISDIR)
    return target
