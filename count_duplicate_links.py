import sys
from collections import Counter

def main():
    if len(sys.argv) < 2:
        print("Uso: python count_duplicate_links.py <arquivo_manifest.txt>")
        sys.exit(1)
        
    filename = sys.argv[1]
    
    links = []
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            for line_number, line in enumerate(f, 1):
                parts = line.strip().split('|')
                if len(parts) > 1:
                    link = parts[1].strip()
                    if link:  # Ignorar links vazios
                        links.append(link)
    except FileNotFoundError:
        print(f"Erro: Arquivo '{filename}' não encontrado.")
        sys.exit(1)
    except Exception as e:
        print(f"Erro ao ler o arquivo: {e}")
        sys.exit(1)
        
    counter = Counter(links)
    
    # Filtra apenas os links que aparecem mais de uma vez
    duplicates = {link: count for link, count in counter.items() if count > 1}
    
    if not duplicates:
        print("Nenhum link duplicado encontrado.")
        return

    print(f"Foram encontrados {len(duplicates)} links únicos que estão duplicados.")
    total_duplicatas = sum(count - 1 for count in duplicates.values())
    print(f"Total de ocorrências redundantes (cópias extras): {total_duplicatas}")
    
    print("\nDetalhes das duplicatas:")
    for link, count in sorted(duplicates.items(), key=lambda x: x[1], reverse=True):
        print(f"[{count}x] {link}")

if __name__ == "__main__":
    main()
