import csv
import shutil
from pathlib import Path

def main():
    csv_file = Path("info_from_hfsplay_ps2.csv")
    manifest_file = Path("catalog_manifest_ps2.txt")
    output_file = Path("catalog_manifest_ps2_temp.txt")

    if not csv_file.exists():
        print(f"Erro: Arquivo {csv_file} não encontrado.")
        return

    if not manifest_file.exists():
        print(f"Erro: Arquivo {manifest_file} não encontrado.")
        return

    print(f"Lendo covers de {csv_file}...")
    covers = {}
    with csv_file.open("r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            filename = row.get("path", "").strip()
            if not filename:
                continue
            
            # Prioriza cover2d, usa cover3d se não tiver
            cover_url = row.get("cover2d_url", "").strip()
            if not cover_url:
                cover_url = row.get("cover3d_url", "").strip()
                
            if cover_url:
                covers[filename] = cover_url

    print(f"Encontradas {len(covers)} capas no CSV.")

    matched = 0
    total = 0
    print(f"Atualizando {manifest_file}...")
    
    with manifest_file.open("r", encoding="utf-8") as f_in, \
         output_file.open("w", encoding="utf-8", newline="\n") as f_out:
         
        for line in f_in:
            line = line.strip().lstrip('\ufeff')
            if not line:
                continue
            
            total += 1
            parts = line.split("|")
            manifest_path = parts[0]
            existing_cover = parts[1] if len(parts) > 1 else ""
            
            filename = manifest_path.split("/")[-1] if "/" in manifest_path else manifest_path
            
            cover_url = covers.get(filename, existing_cover)
            if cover_url:
                f_out.write(f"{manifest_path}|{cover_url}\n")
                if cover_url != existing_cover:
                    matched += 1
            else:
                f_out.write(f"{manifest_path}|\n")
                
    print(f"Concluído! {matched} capas novas adicionadas/atualizadas.")
    print(f"Total de entradas no manifesto: {total}")
    
    # Substitui o manifesto original pelo novo
    shutil.move(str(output_file), str(manifest_file))
    print(f"Arquivo {manifest_file} salvo com sucesso!")

if __name__ == "__main__":
    main()
