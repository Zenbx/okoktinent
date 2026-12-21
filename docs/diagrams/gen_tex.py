"""Regenere, dans dossier_architecture_infra.tex, les sections API et diagrammes par endpoint de chaque service
a partir de docs/diagrams/endpoints.json. Usage : python3 docs/diagrams/gen_tex.py"""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEX = ROOT / "dossier_architecture_infra.tex"
sys.path.insert(0, str(Path(__file__).parent))
from check_diagrams import slug  # noqa: E402

NAMES = {"auth": "Auth", "boutique": "Boutique", "paiement": "Paiement", "livraison": "Livraison", "notification": "Notification"}
# Debut de la section qui suit le bloc genere (chapitre suivant, ou chapitre Deploiement inclus par \input)
NEXT = {"auth": r"\\chapter\{Microservice\s+Boutique", "boutique": r"\\chapter\{Microservice\s+Paiement",
        "paiement": r"\\chapter\{Microservice\s+Livraison", "livraison": r"\\chapter\{Microservice\s+Notification",
        "notification": r"\\input\{deploiement|\\chapter\{Module\s+IA"}


def esc(s: str) -> str:
    for a, b in [("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"),
                 ("_", r"\_"), ("{", r"\{"), ("}", r"\}"), ("~", r"\textasciitilde{}"), ("^", r"\^{}")]:
        s = s.replace(a, b)
    return s


def path_tt(p: str) -> str:
    return r"\texttt{" + esc(p).replace("/", r"/\allowbreak ") + "}"


def block(svc, ops):
    out = [rf"\section{{Description des API REST (\texttt{{{NAMES[svc]}}} --- {len(ops)} endpoints)}}", "",
           r"\begin{longtable}{|>{\raggedright\arraybackslash}p{1.6cm}|>{\raggedright\arraybackslash}p{6.2cm}|>{\raggedright\arraybackslash}p{5.6cm}|>{\raggedright\arraybackslash}p{2.2cm}|}",
           r"\hline", r"\rowcolor{TableHeader} \textbf{M\'eth.} & \textbf{URI} & \textbf{Fonction} & \textbf{Retours} \\", r"\hline", r"\endhead"]
    for o in ops:
        out.append(f"{o['method']} & {path_tt(o['path'])} & {esc(o['summary'])} & {esc(', '.join(o['responses']))} \\\\ \\hline")
    out += [r"\end{longtable}", "",
            r"\section{Diagrammes de s\'equence et d'activit\'e par endpoint (\texttt{" + NAMES[svc] + "})}", ""]
    for o in ops:
        base = f"diagrams/{o['id']}_{slug(o['method'], o['path'])}"
        out.append(rf"\subsubsection*{{{o['method']} {path_tt(o['path'])} --- {esc(o['summary'])}}}")
        for kind, label, w in (("seq", "S\\'equence", r"\textwidth"), ("act", "Activit\\'e", r"0.74\textwidth")):
            out += [r"\begin{figure}[H]", r"\centering",
                    rf"\includegraphics[width={w},height=0.35\textheight,keepaspectratio]{{{base}_{kind}.png}}",
                    rf"\caption{{{label} --- {o['method']} {path_tt(o['path'])}}}", r"\end{figure}"]
        out.append(r"\clearpage")
    return "\n".join(out) + "\n\n"


def main():
    data = json.load(open(ROOT / "docs/diagrams/endpoints.json", encoding="utf-8"))
    tex = TEX.read_text(encoding="utf-8")
    for svc, ops in data.items():
        start = re.search(r"\\section\{Description des API REST \(\\texttt\{%s\}" % NAMES[svc], tex)
        if not start:
            sys.exit(f"section API introuvable pour {svc}")
        nxt = re.search(NEXT[svc], tex[start.end():])
        if not nxt:
            sys.exit(f"fin de bloc introuvable pour {svc}")
        tex = tex[:start.start()] + block(svc, ops) + tex[start.end() + nxt.start():]
    TEX.write_text(tex, encoding="utf-8")
    print("tex mis a jour")


if __name__ == "__main__":
    main()
