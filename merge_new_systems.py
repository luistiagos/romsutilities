"""
merge_new_systems.py
=====================
Executar APÓS run_missing_cover2d_libretro_igdb.py terminar de processar
catalog_manifest_new_systems.txt.

Passos:
  1. Lê catalog_manifest_new_systems.txt (4 campos com covers e titulos)
  2. Apenda ao cleantitles/catalog_manifest.txt (4 campos)
  3. Roda clean_titles.py para gerar catalog_manifest_clean.txt (5 campos com isRepresentative)
  4. Copia catalog_manifest_clean.txt para o asset do Lemuroid

Uso:
    python merge_new_systems.py
"""

import subprocess
import sys
from pathlib import Path

NEW_SYSTEMS_MANIFEST = Path(r"E:\fetchimagers\catalog_manifest_new_systems.txt")
CLEANTITLES_MANIFEST = Path(r"E:\fetchimagers\cleantitles\catalog_manifest.txt")
CLEANTITLES_SCRIPT   = Path(r"E:\fetchimagers\cleantitles\clean_titles.py")
CLEAN_OUTPUT         = Path(r"E:\fetchimagers\cleantitles\catalog_manifest_clean.txt")
LEMUROID_ASSET       = Path(r"E:\projects\lemuroid\Lemuroid\lemuroid-app\src\main\assets\catalog_manifest.txt")

# ── Verificações ──────────────────────────────────────────────────────────────
for f in [NEW_SYSTEMS_MANIFEST, CLEANTITLES_MANIFEST, CLEANTITLES_SCRIPT]:
    if not f.exists():
        print(f"ERRO: arquivo não encontrado: {f}")
        sys.exit(1)

# Verificar se ainda há um .progress.json (sinal de que o script anterior não terminou)
progress = NEW_SYSTEMS_MANIFEST.with_suffix(".txt.progress.json")
if progress.exists():
    print(f"AVISO: {progress.name} ainda existe — o script de covers pode não ter terminado.")
    resp = input("Continuar mesmo assim? [s/N] ").strip().lower()
    if resp != 's':
        print("Cancelado.")
        sys.exit(0)

# ── Passo 1: ler novos sistemas ───────────────────────────────────────────────
print(f"\n[1] Lendo novos sistemas: {NEW_SYSTEMS_MANIFEST}")
new_lines = NEW_SYSTEMS_MANIFEST.read_text(encoding="utf-8").splitlines(keepends=True)
# Filtrar linhas vazias
new_lines = [l for l in new_lines if l.strip()]
print(f"    {len(new_lines)} entradas")

# Verificar que não são duplicatas no manifest existente
existing = CLEANTITLES_MANIFEST.read_text(encoding="utf-8")
existing_paths = set()
for line in existing.splitlines():
    if line.strip():
        existing_paths.add(line.split("|")[0].strip())

new_only = [l for l in new_lines if l.split("|")[0].strip() not in existing_paths]
duplicates = len(new_lines) - len(new_only)
if duplicates:
    print(f"    Ignorando {duplicates} entradas já presentes no manifest")
print(f"    Novas entradas: {len(new_only)}")

# ── Passo 2: apender ao cleantitles/catalog_manifest.txt ─────────────────────
print(f"\n[2] Apendando ao manifest principal: {CLEANTITLES_MANIFEST}")
with open(CLEANTITLES_MANIFEST, "a", encoding="utf-8", newline="\n") as f:
    for line in new_only:
        if not line.endswith("\n"):
            line += "\n"
        f.write(line)
total_after = len(CLEANTITLES_MANIFEST.read_text(encoding="utf-8").splitlines())
print(f"    Total de linhas após merge: {total_after}")

# ── Passo 3: rodar clean_titles.py ───────────────────────────────────────────
print(f"\n[3] Rodando clean_titles.py...")
result = subprocess.run(
    [sys.executable, str(CLEANTITLES_SCRIPT)],
    capture_output=True, text=True, encoding="utf-8"
)
if result.returncode != 0:
    print(f"ERRO em clean_titles.py:\n{result.stderr}")
    sys.exit(1)
print(result.stdout)
clean_count = len(CLEAN_OUTPUT.read_text(encoding="utf-8").splitlines())
print(f"    catalog_manifest_clean.txt: {clean_count} linhas")

# ── Passo 4: copiar para assets do Lemuroid ───────────────────────────────────
print(f"\n[4] Copiando para assets do Lemuroid: {LEMUROID_ASSET}")
import shutil
shutil.copy2(str(CLEAN_OUTPUT), str(LEMUROID_ASSET))
print(f"    Copiado com sucesso!")

print(f"\n{'='*55}")
print(f"Merge concluído!")
print(f"  Novos sistemas: {len(new_only)} entradas adicionadas")
print(f"  Total no manifest: {total_after} linhas (antes do clean_titles)")
print(f"  Output final (5 campos): {LEMUROID_ASSET}")
print(f"\nPróximos passos:")
print(f"  1. Executar a Gradle task 'generatePrebuiltDb' para regenerar o DB pré-built")
print(f"  2. Fazer build e testar o app")
print(f"{'='*55}")
