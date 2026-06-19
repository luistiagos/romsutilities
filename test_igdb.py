import os
import requests
from run_missing_cover2d_libretro_igdb import get_igdb_token

def test_igdb():
    token = get_igdb_token('o5a9ol295axc9x3ypipr4h7smioeo5', 'uxq4nt4q89d973frzfl3lo6nhczmj7')
    headers = {
        'Client-ID': 'o5a9ol295axc9x3ypipr4h7smioeo5',
        'Authorization': f'Bearer {token}',
        'Accept': 'application/json',
    }
    
    query = 'fields name,platforms; search "After Burner"; where platforms = (64); limit 5;'
    r = requests.post('https://api.igdb.com/v4/games', headers=headers, data=query)
    print("IGDB 'After Burner':", r.json())
    
    query = 'fields name,platforms; search "Ace of Aces"; where platforms = (64); limit 5;'
    r = requests.post('https://api.igdb.com/v4/games', headers=headers, data=query)
    print("IGDB 'Ace of Aces':", r.json())

test_igdb()
