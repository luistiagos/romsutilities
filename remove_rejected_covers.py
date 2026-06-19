import csv
import os
import sys

rejected_csv = 'capas_rejeitadas_manual.csv'
manifest_txt = 'catalog_manifest_ps2.txt'
info_csv = 'info_from_hfsplay_ps2.csv'

if not os.path.exists(rejected_csv):
    print(f"ERRO: O arquivo '{rejected_csv}' não foi encontrado na raiz do projeto.")
    print("Por favor, mova o arquivo baixado (provavelmente da sua pasta Downloads) para a pasta ARMSX2 e tente novamente.")
    sys.exit(1)

# Ler os paths rejeitados
rejected_paths = set()
with open(rejected_csv, 'r', encoding='utf-8') as f:
    reader = csv.DictReader(f)
    for row in reader:
        rejected_paths.add(row['Path'])

print(f"Carregados {len(rejected_paths)} jogos para remover a capa.")

# Atualizar catalog_manifest_ps2.txt (limpar a URL)
new_manifest = []
manifest_updated_count = 0
with open(manifest_txt, 'r', encoding='utf-8') as f:
    for line in f:
        line_clean = line.strip('\n')
        if not line_clean:
            continue
        
        if '|' in line_clean:
            path, url = line_clean.split('|', 1)
            if path in rejected_paths:
                new_manifest.append(path + '|')
                manifest_updated_count += 1
            else:
                new_manifest.append(line_clean)
        else:
            new_manifest.append(line_clean)

with open(manifest_txt, 'w', encoding='utf-8') as f:
    for line in new_manifest:
        f.write(line + '\n')
print(f"Atualizado '{manifest_txt}': {manifest_updated_count} capas removidas.")

# Atualizar info_from_hfsplay_ps2.csv (limpar cover2d_url e cover2d)
new_info = []
info_updated_count = 0
rejected_filenames = {os.path.basename(p) for p in rejected_paths}

with open(info_csv, 'r', encoding='utf-8') as f:
    reader = csv.reader(f)
    header = next(reader)
    new_info.append(header)
    
    try:
        path_idx = header.index('path')
        cover2d_url_idx = header.index('cover2d_url')
        cover2d_idx = header.index('cover2d')
    except ValueError as e:
        print(f"Erro ao encontrar colunas no CSV: {e}")
        sys.exit(1)
        
    for row in reader:
        if len(row) > path_idx:
            filename = row[path_idx]
            # O nome do arquivo no info.csv às vezes está com aspas? O csv.reader já trata aspas.
            if filename in rejected_filenames:
                if len(row) > cover2d_url_idx:
                    row[cover2d_url_idx] = ''
                if len(row) > cover2d_idx:
                    row[cover2d_idx] = ''
                info_updated_count += 1
        new_info.append(row)

with open(info_csv, 'w', newline='', encoding='utf-8') as f:
    writer = csv.writer(f)
    writer.writerows(new_info)
    
print(f"Atualizado '{info_csv}': {info_updated_count} capas removidas (cover2d e cover2d_url zerados).")
print("Processo finalizado com sucesso!")
