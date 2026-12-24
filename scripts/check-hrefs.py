#!/usr/bin/env python3
import html
import re, sys


def is_allowed(href: str) -> bool:
    if href.startswith(('/', 'http', '#')):
        return True
    # The footer email link is numeric-character-reference obfuscated
    # (&#109;&#97;...) so bots scraping raw HTML can't lift a plain mailto:
    # address; decode before checking so this still validates as a real link.
    decoded = html.unescape(href)
    return decoded.startswith('mailto:')


def main():
    with open('herramientas/index.html', encoding='utf-8') as fh:
        hrefs = re.findall(r'href=["\']([^"\']+)["\']', fh.read())
    bad = [h for h in hrefs if not is_allowed(h)]
    if bad:
        print('BAD_HREFS', bad)
        return 2
    print('HREF-OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
