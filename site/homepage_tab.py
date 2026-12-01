"""Put the current rankings page (site/index.html) into the VYPE Homepage's Rankings tab.

    python3 site/homepage_tab.py <homepage.html> site/index.html

<homepage.html> is the live Homepage page after site/unwrap_page.py. Only two parts of it are replaced:
the Rankings tab's <template id="t-rankings"> and its <script>VYPE.def("rankings",...)</script>.
Everything else (other desks' tabs, the Homepage's own band styling at the end of the tab's CSS) is kept
byte for byte. The file is rewritten in place and the script prints "tab: updated" or "tab: unchanged".

The tab differs from the standalone page only by the fixed edits in STYLE/BODY/SCRIPT below. Each edit must
apply exactly once; if site/index.html changes so that one no longer matches, this exits with an error and
nothing is written (the run then publishes the data files with the Homepage page unchanged and says so).
"""
import sys

TPL_OPEN = '<template id="t-rankings">'
SCRIPT_OPEN = '<script>VYPE.def("rankings",'
FN_OPEN = 'function(document,window,claude){\n'
SCRIPT_CLOSE = '\n});</script>'
EXTRA_MARK = '\n\n:host{display:block}'   # start of the Homepage's own CSS appended to the tab's CSS

STYLE = [  # the page's root/body become the tab's shadow host and wrapper; sticky bar and drawer sit under the Homepage's tab bar
    (':root{color-scheme:light dark;', ':host{color-scheme:light dark;'),
    (':root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}',
     ':host([data-theme=light]){color-scheme:light}:host([data-theme=dark]){color-scheme:dark}'),
    ('\nbody{margin:0;', '\n.tb{margin:0;'),
    ('.bar{position:sticky;top:0;', '.bar{position:sticky;top:var(--vype-bar,0px);'),
    ('.drawer{position:fixed;inset:0;', '.drawer{position:fixed;inset:var(--vype-bar,0px) 0 0 0;'),
]
BODY = [  # wrapper div and the Homepage's masthead style and logo
    ('\n<header class="mast band"><div class="wrap">\n <img src="vype-logo.png" alt="VYPE">',
     '<div class="tb">\n<header class="mast band vype-band"><div class="wrap">\n <img class="vype-mark" src="vype-logo-sm.png" alt="VYPE">'),
]
SCRIPT = [  # data lives under hoops/; views switch in-tab instead of through the page's URL hash
    ("getJSON('data/", "getJSON('hoops/data/", 3),
    ("function readHash(){", "let HH='';\nfunction readHash(){", 1),
    ("(location.hash||'')", "(HH||'')", 1),
    ("function go(g,v,mt){location.hash=g+'-'+v+(v!=='about'&&mt?'-'+mt:'')}",
     "function go(g,v,mt){HH='#'+(g+'-'+v+(v!=='about'&&mt?'-'+mt:''));hide();render()}", 1),
    ("window.addEventListener('hashchange',()=>{hide();render()});\n", "", 1),
]


def fail(msg):
    sys.exit('homepage_tab: ' + msg + ' (Homepage page left unchanged)')


def between(s, a, b, start=0):
    i = s.find(a, start)
    if i < 0:
        fail(f'missing {a!r}')
    j = s.find(b, i + len(a))
    if j < 0:
        fail(f'missing {b!r} after {a!r}')
    return i + len(a), j


def apply(text, edits, where):
    for e in edits:
        old, new, n = (e + (1,))[:3] if len(e) == 2 else e
        c = text.count(old)
        if c != n:
            fail(f'{where}: expected {n} of {old[:60]!r}, found {c}')
        text = text.replace(old, new)
    return text


def tab_parts(page, live_style):
    """Build the tab's template content and script body from the standalone page."""
    s0, s1 = between(page, '<style>', '</style>')
    b0, b1 = between(page, '<body>', '<script>')
    c0, c1 = between(page, '<script>', '</script>', b1 - len('<script>'))
    k = live_style.find(EXTRA_MARK)
    if k < 0:
        fail('the Homepage CSS block at the end of the Rankings tab style was not found')
    style = apply(page[s0:s1], STYLE, 'style')
    style = style.rstrip('\n') + live_style[k:]
    body = apply(page[b0:b1], BODY, 'body') + '\n</div>'
    return '<style>' + style + '</style>' + body, apply(page[c0:c1], SCRIPT, 'script')


def main(home_path, page_path):
    home = open(home_path, encoding='utf-8').read()
    page = open(page_path, encoding='utf-8').read()
    t0, t1 = between(home, TPL_OPEN, '</template>')
    ls0, ls1 = between(home[t0:t1], '<style>', '</style>')
    tpl, script = tab_parts(page, home[t0:t1][ls0:ls1])
    sc = home.find(SCRIPT_OPEN)
    if sc < 0:
        fail('Rankings tab script not found')
    f0, f1 = between(home, FN_OPEN, SCRIPT_CLOSE, sc)
    if home.count(TPL_OPEN) != 1 or home.count(SCRIPT_OPEN) != 1:
        fail('more than one Rankings tab in the page')
    if t1 < f0:
        out = home[:t0] + tpl + home[t1:f0] + script + home[f1:]
    else:
        fail('unexpected order: Rankings script before its template')
    if out == home:
        print('tab: unchanged')
        return
    open(home_path, 'w', encoding='utf-8').write(out)
    print('tab: updated')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
