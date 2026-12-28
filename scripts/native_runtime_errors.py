"""Recognize irreversible renderer failure without hiding recoverable resize events."""


def graphics_device_lost(line):
    if isinstance(line,str):line=line.encode('utf-8','replace')
    line=line.lstrip()
    return((line.startswith(b'[D3D8-VK] ')and b' failed (-4)'in line)
        or(line.startswith(b'[mvk-error] ')and b'VK_ERROR_DEVICE_LOST'in line))


def first_graphics_device_loss(text):
    return next((line for line in text.splitlines()if graphics_device_lost(line)),None)



def require_healthy_graphics(path):
    """Replay the actual log rather than trusting an older report's fault list."""
    with open(path,'rb')as stream:
        for line in stream:
            if graphics_device_lost(line):
                raise ValueError('native graphics device lost: '+line.decode('utf-8','replace').strip()[:240])
