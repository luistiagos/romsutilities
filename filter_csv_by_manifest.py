import argparse
import csv
import os

def filter_csv(manifest_path, csv_input_path, csv_output_path):
    if not os.path.exists(manifest_path):
        print(f"Erro: Arquivo manifest '{manifest_path}' não encontrado.")
        return
    if not os.path.exists(csv_input_path):
        print(f"Erro: Arquivo CSV '{csv_input_path}' não encontrado.")
        return

    # 1. Ler o manifest e encontrar os arquivos que POSSUEM capa
    has_cover = set()
    with open(manifest_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            
            parts = line.split('|')
            if len(parts) >= 2 and parts[1].strip():
                # Tem URL de capa
                filepath = parts[0].strip()
                filename = os.path.basename(filepath)
                has_cover.add(filename)

    print(f"Total de jogos COM capa no manifest: {len(has_cover)}")

    # 2. Ler o CSV e filtrar
    records_kept = 0
    records_removed = 0
    
    with open(csv_input_path, 'r', encoding='utf-8') as f_in, \
         open(csv_output_path, 'w', encoding='utf-8', newline='') as f_out:
         
        reader = csv.reader(f_in)
        writer = csv.writer(f_out)
        
        try:
            header = next(reader)
            writer.writerow(header)
            
            # Descobrir o índice da coluna 'path' (onde fica o nome do arquivo)
            path_idx = -1
            if 'path' in header:
                path_idx = header.index('path')
            else:
                # Fallback
                print("Aviso: coluna 'path' não encontrada no header, usando a coluna 1 por padrão.")
                path_idx = 1
                
        except StopIteration:
            print("CSV de entrada está vazio.")
            return

        for row in reader:
            if len(row) > path_idx:
                filename = row[path_idx]
                if filename in has_cover:
                    writer.writerow(row)
                    records_kept += 1
                else:
                    records_removed += 1
            else:
                # Linha fora do padrão, mantemos por precaução
                writer.writerow(row)

    print(f"Filtragem concluída!")
    print(f"Registros mantidos (com capa): {records_kept}")
    print(f"Registros removidos (sem capa): {records_removed}")
    print(f"Novo CSV salvo em: {csv_output_path}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Cria um novo CSV apenas com os registros que possuem capa no manifest.')
    parser.add_argument('--manifest', required=True, help='Arquivo manifest.txt de entrada')
    parser.add_argument('--csv-in', required=True, help='Arquivo CSV de entrada')
    parser.add_argument('--csv-out', required=True, help='Arquivo CSV de saída')
    
    args = parser.parse_args()
    filter_csv(args.manifest, args.csv_in, args.csv_out)
