"""Acabamento e conferência dos guias.
  finish.py font SAIDA.ttf            corta a Bahnschrift variável no peso usado nos títulos
  finish.py pdf BRUTO.pdf DADOS.json SAIDA.pdf   metadados, marcadores e checagens (sai com 1 se algo falhar)
"""
import json
import sys


def font(out):
    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont
    f = TTFont("C:/Windows/Fonts/bahnschrift.ttf")
    instantiateVariableFont(f, {"wght": 600, "wdth": 100}, inplace=True)
    f.save(out)


def lum(c):
    v = [(c >> s & 255) / 255 for s in (16, 8, 0)]
    v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]


def ratio(a, b):
    a, b = sorted((lum(a), lum(b)))
    return (b + .05) / (a + .05)


def pdf(raw, meta, out):
    import collections
    import pymupdf
    m = json.load(open(meta, encoding="utf-8"))
    d = pymupdf.open(raw)
    d.set_metadata({"title": m["title"], "author": "Ricardo Candido / Reprograme", "subject": m["subject"],
                    "keywords": m["keywords"], "creator": "REDEVKIT docs/pdf", "producer": d.metadata["producer"],
                    "creationDate": d.metadata["creationDate"], "modDate": pymupdf.get_pdf_now()})
    marks = m["report"]["marks"]
    d.set_toc([[x["l"], (f'{x["n"]}. ' if x.get("n") else "") + x["t"], x["pg"]] for x in marks])
    cat = d.pdf_catalog()
    d.xref_set_key(cat, "Lang", "(pt-BR)")
    d.xref_set_key(cat, "ViewerPreferences", "<</DisplayDocTitle true>>")
    d.xref_set_key(cat, "PageMode", "/UseOutlines")
    bad, sizes, low = [], collections.Counter(), []
    for i, p in enumerate(d, 1):
        if (round(p.rect.width), round(p.rect.height)) != (595, 842):
            bad.append(f"p{i}: tamanho {p.rect}")
        px = p.get_pixmap(dpi=144)
        for b in p.get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                for s in ln["spans"]:
                    t = s["text"].strip()
                    if not t:
                        continue
                    sizes[round(s["size"] * 2) / 2] += len(t)
                    if "\ufffd" in t or "\u25a1" in t:
                        bad.append(f"p{i}: glifo ausente em {t[:40]!r}")
                    x0, y0, x1, y1 = s["bbox"]
                    if s["alpha"] < 200:
                        continue
                    # fundo = cor mais comum em volta do texto
                    c = collections.Counter()
                    for k in range(24):
                        x = min(max(int((x0 - 1 + (x1 - x0 + 2) * k / 23) * 2), 0), px.width - 1)
                        for y in (y0 + .5, y0 + 1, y1 - 1, y1 - .5):
                            c[px.pixel(x, min(max(int(y * 2), 0), px.height - 1))] += 1
                    r, g, bl = c.most_common(1)[0][0]
                    q = ratio(s["color"], r << 16 | g << 8 | bl)
                    if q < 4.5:
                        low.append((i, round(q, 1), t[:36]))
    for r in m["report"]["rep"]:
        if r["over"] or r["wide"]:
            bad.append(f'p{r["page"]}: conteúdo não cabe {r["wide"][:3]}')
        if (r["fill"] or 0) < 30:
            bad.append(f'p{r["page"]}: página quase vazia')
    small = {k: v for k, v in sizes.items() if k < 8}
    if small:
        bad.append(f"texto abaixo de 8 pt: {small}")
    d.save(out, garbage=3, deflate=True)
    links = sum(len(p.get_links()) for p in d)
    with pymupdf.open(out) as e:
        tagged = "StructTreeRoot" in e.xref_object(e.pdf_catalog())
    if not tagged:
        bad.append("sem tags de acessibilidade")
    print(f"== {out.split('/')[-1].split(chr(92))[-1]}: {len(d)} páginas, {links} links, {len(marks)} marcadores, tags {tagged}")
    print("   ocupação:", " ".join(f'{r["page"]}:{r["fill"]}{"*" if r["pinned"] else ""}' for r in m["report"]["rep"]))
    print("   tamanhos:", dict(sorted(sizes.items())), "| fontes:", sorted({f[3].split("+")[-1] + "/" + f[2] for p in d for f in p.get_fonts()}))
    if low:
        print("   contraste < 4,5:", low[:14], len(low))
    for b in bad:
        print("   FALHA", b)
    return 1 if bad else 0


if __name__ == "__main__":
    if sys.argv[1] == "font":
        font(sys.argv[2])
    else:
        sys.exit(pdf(*sys.argv[2:5]))
