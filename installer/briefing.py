"""Embed only approved, manually inspected screenshots of the built-in samples."""
from argparse import ArgumentParser
from base64 import b64encode
from pathlib import Path

IMAGES = ('paired-ide', 'paired-browser', 'dual-ide', 'dual-web', 'ubuntu-cx')


def render(images, output):
    script = Path(__file__).with_suffix('.html').read_text(encoding='utf8')
    for name in IMAGES:
        raw = (images / (name + '.png')).read_bytes()
        if not raw.startswith(b'\x89PNG\r\n\x1a\n'):
            raise ValueError(name + ' is not a PNG')
        script = script.replace('@@' + name + '@@', 'data:image/png;base64,' + b64encode(raw).decode('ascii'))
    if '@@' in script:
        raise ValueError('Unknown template item')
    output.write_text(script, encoding='utf8')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('images', type=Path)
    parser.add_argument('output', type=Path)
    opt = parser.parse_args()
    render(opt.images, opt.output)
