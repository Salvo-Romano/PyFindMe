import io
import os
import re
import json
import time
import requests
import hashlib


class VitaminClient:
    def __init__(self, api_key=None, cache_file="vitamin_cache.json"):
        self.base_url = "https://vitamin.r2.enst.fr/api/v1/model-checking"
        self.api_key = api_key
        self.cache_file = cache_file
        
        self.cache = {}
        self.cache_hits = 0
        self.api_calls = 0
        self.unsaved_changes = 0
        
        self._load_cache()

    def _load_cache(self):
        """Carica il database locale se esiste."""
        if os.path.exists(self.cache_file):
            try:
                with open(self.cache_file, "r", encoding="utf-8") as f:
                    self.cache = json.load(f)
                print(f"💽 [VITAMIN CACHE] Caricati {len(self.cache)} DAG/Formule da disco.")
            except Exception as e:
                print(f"⚠️ [VITAMIN CACHE] Errore lettura disco ({e}). Inizializzazione pulita.")
                self.cache = {}

    def save_cache(self):
        """Forza il salvataggio su disco del dizionario corrente."""
        if self.unsaved_changes > 0:
            try:
                with open(self.cache_file, "w", encoding="utf-8") as f:
                    json.dump(self.cache, f)
                self.unsaved_changes = 0
            except Exception as e:
                print(f"⚠️ [VITAMIN CACHE] Fallito salvataggio su disco: {e}")

    def _get_headers(self):
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _make_cache_key(self, model_text, formula, logic, generate_trace):
        request_string = f"{model_text}_|||_{formula}_|||_{logic}_|||_{generate_trace}"
        return hashlib.md5(request_string.encode("utf-8")).hexdigest()

    @staticmethod
    def _sanitize_model(model_text):
        """Converte la prima lettera delle proposizioni atomiche in minuscolo per ViTAMiN."""
        lines = model_text.splitlines()
        try:
            idx = lines.index("Atomic_propositions") + 1
            if idx < len(lines):
                aps = lines[idx].split()
                lines[idx] = " ".join(ap[0].lower() + ap[1:] if ap and ap[0].isupper() else ap for ap in aps)
        except ValueError:
            pass
        return "\n".join(lines)

    @staticmethod
    def _sanitize_formula(formula):
        """Converte la prima lettera delle AP in minuscolo e parentesizza le formule composte per ViTAMiN."""
        f = re.sub(r"\b([A-Z])([a-zA-Z0-9_]+)\b", lambda m: m.group(1).lower() + m.group(2), formula)
        f = re.sub(r"^([EA]\s*[FGX])\s+([^()]+?\s+(?:and|or)\s+[^()]+)$", r"\1 (\2)", f.strip())
        return f

    def _post_with_retry(self, url, data, model_text, timeout=30, max_retries=3):
        """Esegue la POST gestendo automaticamente il rate limit HTTP 429."""
        headers = self._get_headers()
        response = None
        for attempt in range(max_retries):
            files = {
                "file": ("model.txt", io.BytesIO(model_text.encode("utf-8")), "text/plain")
            }
            response = requests.post(url, headers=headers, data=data, files=files, timeout=timeout)
            
            if response.status_code == 429:
                retry_after = int(response.headers.get("Retry-After", 61))
                print(f"⏳ [VITAMIN 429] Rate limit raggiunto. Attendo {retry_after}s (tentativo {attempt + 1}/{max_retries})...")
                time.sleep(retry_after)
                continue
                
            return response
        return response

    def verify_formula(self, model_text, formula, logic="CTL", generate_trace=False):
        request_hash = self._make_cache_key(model_text, formula, logic, generate_trace)
        
        if request_hash in self.cache:
            self.cache_hits += 1
            cached_data = self.cache[request_hash]
            return cached_data[0], cached_data[1]
            
        self.api_calls += 1
        url = f"{self.base_url}/execute"
        sanitized_model = self._sanitize_model(model_text)
        sanitized_formula = self._sanitize_formula(formula)

        data = {
            "logic": logic,
            "formula": sanitized_formula,
            "generate_trace": "true" if generate_trace else "false"
        }

        try:
            response = self._post_with_retry(url, data, sanitized_model, timeout=15)
            
            if response.status_code == 200:
                res_json = response.json()
                
                if not res_json.get("success", True) or res_json.get("error"):
                    err_msg = res_json.get("error") or res_json.get("error_details", {}).get("message", res_json.get("result", "Unknown error"))
                    print(f"[VITAMIN LOGIC ERROR]: {err_msg}")
                    result = (False, res_json)
                else:
                    verification = res_json.get("verification", {})
                    is_satisfied = verification.get("initial_state_satisfied", False)
                    result = (is_satisfied, res_json)
                    
                self.cache[request_hash] = result
                self.unsaved_changes += 1
                
                if self.unsaved_changes >= 50:
                    self.save_cache()
                    
                return result
            else:
                print(f"[VITAMIN API ERROR] Status {response.status_code}: {response.text}")
                return False, {"error": response.text}
                
        except Exception as e:
            print(f"[VITAMIN CONNECTION ERROR]: {e}")
            return False, {"error": str(e)}

    def verify_formulas_batch(self, model_text, formulas, logic="CTL", generate_trace=False):
        """
        Verifica una lista di formule sullo stesso modello in una SINGOLA chiamata HTTP
        a /execute-batch (sfruttando prima la cache locale per ogni formula).
        """
        results = {}
        missing_formulas = []

        for f in formulas:
            req_hash = self._make_cache_key(model_text, f, logic, generate_trace)
            if req_hash in self.cache:
                self.cache_hits += 1
                cached_data = self.cache[req_hash]
                results[f] = (cached_data[0], cached_data[1])
            else:
                missing_formulas.append(f)

        if not missing_formulas:
            return results

        self.api_calls += 1
        url = f"{self.base_url}/execute-batch"
        sanitized_model = self._sanitize_model(model_text)
        sanitized_formulas = [self._sanitize_formula(f) for f in missing_formulas]

        data = {
            "logic": logic,
            "formulas": "\n".join(f"{f};" for f in sanitized_formulas),
            "generate_trace": "true" if generate_trace else "false"
        }

        try:
            response = self._post_with_retry(url, data, sanitized_model, timeout=60)
            
            if response.status_code == 200:
                batch_json = response.json()
                
                for idx, item in enumerate(batch_json):
                    orig_f = missing_formulas[idx] if idx < len(missing_formulas) else item.get("formula", "").rstrip(";")
                    
                    if not item.get("success", True) or item.get("error"):
                        err_msg = item.get("error") or item.get("error_details", {}).get("message", "Batch error")
                        res_pair = (False, {"error": err_msg})
                    else:
                        verification = item.get("verification", {})
                        is_sat = verification.get("initial_state_satisfied", False)
                        sat_states = verification.get("satisfying_states", [])
                        
                        normalized = {
                            "verification": {
                                "initial_state_satisfied": bool(is_sat),
                                "satisfying_states": sat_states
                            }
                        }
                        res_pair = (bool(is_sat), normalized)

                    results[orig_f] = res_pair
                    if (not generate_trace) or (not res_pair[0]) or res_pair[1].get("verification", {}).get("satisfying_states"):
                        req_hash = self._make_cache_key(model_text, orig_f, logic, generate_trace)
                        self.cache[req_hash] = res_pair
                        self.unsaved_changes += 1

                if self.unsaved_changes >= 50:
                    self.save_cache()
            else:
                print(f"[VITAMIN BATCH ERROR] Status {response.status_code}: {response.text}")
                for f in missing_formulas:
                    results[f] = (False, {"error": response.text})

        except Exception as e:
            print(f"[VITAMIN BATCH CONNECTION ERROR]: {e}")
            for f in missing_formulas:
                results[f] = (False, {"error": str(e)})

        return results

    def print_cache_stats(self):
        total = self.cache_hits + self.api_calls
        if total > 0:
            saving = (self.cache_hits / total) * 100
            print(f"🧠 [VITAMIN CACHE] Hit: {self.cache_hits} | API Calls: {self.api_calls} | Risparmio: {saving:.1f}%")