
"""
tests.test
----------

Integration tests script.
Contains simple functional tests to verify API endpoints manually.
"""

import os
import requests
base_url = os.getenv("API_URL", "http://127.0.0.1:8000")


def test_upload_file(endpoint, headers, file_path,client_id:int, key:str, indent:str='  '):
    url = f"{base_url}/{endpoint}"
    with open(file_path, "rb") as f:
        # Tuple format: (filename, fileobj, content_type)
        files = {
            "file": ("data_json.zip", f, "application/x-zip-compressed")
        }
        try:
            resp = requests.post(url, headers=headers, files=files, timeout=30)
            resp.raise_for_status()  # lève une exception si statut >= 400
            # Si l'API renvoie du JSON :
            print(f"{indent}Status:", resp.status_code)
            print(f"{indent}Response JSON:", resp.json())
            return resp.json()
        except requests.HTTPError as e:
            print(f"{indent}HTTP error:", e)
            # Si le serveur renvoie un texte/JSON d'erreur
            print(f"{indent}Body:", resp.text if 'resp' in locals() else "(no response body)")
            return False

def delete(endpoint:str,headers:dict, payload=None, indent:str='  '):
    url = f"{base_url}/{endpoint}"

    try:
        resp = requests.delete(url, headers=headers, json=payload, timeout=30)
        print(f"{indent}Status:", resp.status_code)
        # Selon la réponse:
        try:
            print(f"{indent}Response JSON:", resp.json())
        except ValueError:
            print(f"{indent}Response text:", resp.text)
        resp.raise_for_status()
        return resp.json()
    except requests.HTTPError as e:
        print(f"{indent}HTTP error:", e)
        print(f"{indent}Body:", resp.text if 'resp' in locals() else "(no response body)")
        return False
    except requests.RequestException as e:
        print(f"{indent}Request Error:", e)
        print(f"{indent}Body:", resp.text if 'resp' in locals() else "(no response body)")
        return False

def post(endpoint:str, headers:dict, payload, indent:str='  '):
    
    url = f"{base_url}/{endpoint}"

    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=30)
        print(f"{indent}Status:", resp.status_code)
        # Selon la réponse:
        try:
            print(f"{indent}Response JSON:", resp.json())
        except ValueError:
            print(f"{indent}Response text:", resp.text)
        resp.raise_for_status()
        return resp.json()
    except requests.HTTPError as e:
        print(f"{indent}HTTP error:", e)
        print(f"{indent}Body:", resp.text if 'resp' in locals() else "(no response body)")
        return False
    except requests.RequestException as e:
        print(f"{indent}Request Error:", e)
        print(f"{indent}Body:", resp.text if 'resp' in locals() else "(no response body)")
        return False

def test_upload_endpoint(file_path:str, count:int,client_id:int, key:str):
    
    headers = {
        "accept": "application/json",
        "X-client-ID": str(client_id),
        "X-API-Key": key,
        # Ne    # Ne PAS mettre 'Content-Type' ici: requests s'en charge pour multipart
    }

    # Ouvrez le fichier en mode binaire
    file_path = "../data/"+file_path
    
    r = test_upload_file("responses/upload",headers, file_path)
    if not r:
        return 1
    else:
        if r.get("count", None) != count:
            print("Bad Count")
            return 1
        return 0
    
def test_upload_json_endpoint(client_id:int, key:str):
    headers = {
        "accept": "application/json",
        "X-client-ID": str(client_id),
        "X-API-Key": key,
        # Ne    # Ne PAS mettre 'Content-Type' ici: requests s'en charge pour multipart
    }
    payload = [
        {
            "id": "r00vk",
            "responses": {
                "1": 5, "2": 5, "3": 4, "4": 3, "5": 4, "6": 5, "7": 3,
                "8": 3, "9": 2, "10": 5, "11": 4, "12": 1, "13": 1, "14": 2,
                "15": 4, "16": 2, "17": 1, "18": 1, "19": 3, "20": 3, "21": 3,
                "22": 5, "23": 3, "24": 3, "25": 1, "26": 1, "27": 2
            }
        },
        {
            "id": "fv9Q0",
            "responses": {
                "1": 5, "2": 5, "3": 2, "4": 4, "5": 1, "6": 5, "7": 3,
                "8": 3, "9": 1, "10": 4, "11": 4, "12": 2, "13": 1, "14": 1,
                "15": 4, "16": 4, "17": 4, "18": 4, "19": 2, "20": 4, "21": 3,
                "22": 3, "23": 4, "24": 3, "25": 1, "26": 3, "27": 4
            }
        }
    ]
    r=post('responses/upload-json',headers, payload)
    if not r:
        return 1
    else:
        if r.get("count", None) != 2:
            print("Bad Count")
            return 1
        return 0
    
def test_upload_one_endpoint(client_id:int, key:str):
    headers = {
        "accept": "application/json",
        "X-client-ID": str(client_id),
        "X-API-Key": key,
        # Ne    # Ne PAS mettre 'Content-Type' ici: requests s'en charge pour multipart
    }
    payload = {
            "id": "r00vk",
            "responses": {
                "1": 5, "2": 5, "3": 4, "4": 3, "5": 4, "6": 5, "7": 3,
                "8": 3, "9": 2, "10": 5, "11": 4, "12": 1, "13": 1, "14": 2,
                "15": 4, "16": 2, "17": 1, "18": 1, "19": 3, "20": 3, "21": 3,
                "22": 5, "23": 3, "24": 3, "25": 1, "26": 1, "27": 2
            }
        }
    r=post('responses/upload-one',headers, payload)
    if not r:
        return 1
    else:
        if r.get("id", None) != "r00vk":
            print("Bad Result (not Id inserted)")
            return 1
        return 0
    
def test_clear_endpoint(client_id:int, key:str):
    headers = {
        "accept": "application/json",
        "X-client-ID": str(client_id),
        "X-API-Key": key,
        # Ne    # Ne PAS mettre 'Content-Type' ici: requests s'en charge pour multipart
    }
    
    r=delete('responses/clear',headers)
    if not r:
        return 1
    else:
        if r.get("status", None) != "ok":
            print("Bad Result (bad status)")
            return 1
        return 0
    
client_id = int(os.getenv("CLIENT_ID", "1"))
key = os.getenv("API_KEY", "demo-api-key")
errors=0
print(f"Test endpoint responses/clear")
errors+=test_clear_endpoint( client_id, key)
print(f"Test endpoint responses/upload using data_json.zip")
errors+=test_upload_endpoint("data_json.zip", client_id, key)
print(f"Test endpoint responses/upload using data_csv.zip")
errors+=test_upload_endpoint("data_csv.zip", client_id,key)
print(f"Test endpoint responses/upload_json with 2 rows")
errors+=test_upload_json_endpoint(client_id,key)