#!/usr/bin/env python3
"""
ParaDeep Backend API Testing
Tests all API endpoints for the paratope prediction service
"""

import requests
import sys
import json
from datetime import datetime
from typing import Dict, List, Any

class ParaDeepAPITester:
    def __init__(self, base_url="http://localhost:8000"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.tests_run = 0
        self.tests_passed = 0
        self.test_results = []

    def log_test(self, name: str, success: bool, details: str = ""):
        """Log test result"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
        
        result = {
            "test": name,
            "success": success,
            "details": details,
            "timestamp": datetime.now().isoformat()
        }
        self.test_results.append(result)
        
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{status} - {name}")
        if details:
            print(f"    {details}")

    def test_health_endpoint(self) -> bool:
        """Test /api/health endpoint"""
        try:
            response = requests.get(f"{self.api_url}/health", timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if data.get("status") == "healthy" and data.get("service") == "paradeep":
                    self.log_test("Health Check", True, f"Status: {data}")
                    return True
                else:
                    self.log_test("Health Check", False, f"Unexpected response: {data}")
                    return False
            else:
                self.log_test("Health Check", False, f"Status code: {response.status_code}")
                return False
                
        except Exception as e:
            self.log_test("Health Check", False, f"Error: {str(e)}")
            return False

    def test_samples_endpoint(self) -> bool:
        """Test /api/samples endpoint"""
        try:
            response = requests.get(f"{self.api_url}/samples", timeout=10)
            
            if response.status_code == 200:
                samples = response.json()
                
                if not isinstance(samples, list):
                    self.log_test("Get Samples", False, "Response is not a list")
                    return False
                
                if len(samples) == 0:
                    self.log_test("Get Samples", False, "No samples returned")
                    return False
                
                # Check sample structure
                expected_antibodies = ["Trastuzumab", "Rituximab", "Pembrolizumab", "Adalimumab"]
                found_antibodies = [s.get("name", "").split()[0] for s in samples]
                
                missing = [ab for ab in expected_antibodies if ab not in str(found_antibodies)]
                if missing:
                    self.log_test("Get Samples", False, f"Missing antibodies: {missing}")
                    return False
                
                # Validate sample structure
                for sample in samples:
                    required_fields = ["name", "description", "heavy_chain", "light_chain"]
                    for field in required_fields:
                        if field not in sample:
                            self.log_test("Get Samples", False, f"Missing field '{field}' in sample")
                            return False
                
                self.log_test("Get Samples", True, f"Found {len(samples)} samples with all required fields")
                return True
            else:
                self.log_test("Get Samples", False, f"Status code: {response.status_code}")
                return False
                
        except Exception as e:
            self.log_test("Get Samples", False, f"Error: {str(e)}")
            return False

    def test_predict_endpoint(self) -> bool:
        """Test /api/predict endpoint with sample sequence"""
        try:
            # Test with a short valid sequence
            test_sequence = "EVQLVESGGGLVQPGGSLRLSCAASGFNIKDTYIH"
            payload = {
                "sequence": test_sequence,
                "chain_type": "H"
            }
            
            response = requests.post(
                f"{self.api_url}/predict", 
                json=payload, 
                timeout=30,
                headers={"Content-Type": "application/json"}
            )
            
            if response.status_code == 200:
                result = response.json()
                
                # Validate response structure
                required_fields = ["sequence", "chain_type", "residues", "paratope_count", "total_residues"]
                for field in required_fields:
                    if field not in result:
                        self.log_test("Predict Single", False, f"Missing field '{field}' in response")
                        return False
                
                # Validate residues structure
                if not isinstance(result["residues"], list):
                    self.log_test("Predict Single", False, "Residues is not a list")
                    return False
                
                if len(result["residues"]) != len(test_sequence):
                    self.log_test("Predict Single", False, f"Residue count mismatch: {len(result['residues'])} vs {len(test_sequence)}")
                    return False
                
                # Check first residue structure
                if result["residues"]:
                    residue = result["residues"][0]
                    required_residue_fields = ["position", "amino_acid", "score", "is_paratope"]
                    for field in required_residue_fields:
                        if field not in residue:
                            self.log_test("Predict Single", False, f"Missing field '{field}' in residue")
                            return False
                
                paratope_count = sum(1 for r in result["residues"] if r["is_paratope"])
                if paratope_count != result["paratope_count"]:
                    self.log_test("Predict Single", False, f"Paratope count mismatch: {paratope_count} vs {result['paratope_count']}")
                    return False
                
                self.log_test("Predict Single", True, f"Predicted {result['paratope_count']} paratopes out of {result['total_residues']} residues")
                return True
            else:
                self.log_test("Predict Single", False, f"Status code: {response.status_code}, Response: {response.text}")
                return False
                
        except Exception as e:
            self.log_test("Predict Single", False, f"Error: {str(e)}")
            return False

    def test_predict_light_chain(self) -> bool:
        """Test prediction with light chain"""
        try:
            test_sequence = "DIQMTQSPSSLSASVGDRVTITCRASQDVNTAVA"
            payload = {
                "sequence": test_sequence,
                "chain_type": "L"
            }
            
            response = requests.post(
                f"{self.api_url}/predict", 
                json=payload, 
                timeout=30,
                headers={"Content-Type": "application/json"}
            )
            
            if response.status_code == 200:
                result = response.json()
                
                if result["chain_type"] != "L":
                    self.log_test("Predict Light Chain", False, f"Wrong chain type: {result['chain_type']}")
                    return False
                
                self.log_test("Predict Light Chain", True, f"Light chain prediction successful")
                return True
            else:
                self.log_test("Predict Light Chain", False, f"Status code: {response.status_code}")
                return False
                
        except Exception as e:
            self.log_test("Predict Light Chain", False, f"Error: {str(e)}")
            return False

    def test_predict_invalid_sequence(self) -> bool:
        """Test prediction with invalid sequence"""
        try:
            payload = {
                "sequence": "",  # Empty sequence
                "chain_type": "H"
            }
            
            response = requests.post(
                f"{self.api_url}/predict", 
                json=payload, 
                timeout=10,
                headers={"Content-Type": "application/json"}
            )
            
            # Should handle empty sequence gracefully
            if response.status_code == 200:
                result = response.json()
                if result.get("error") or len(result.get("residues", [])) == 0:
                    self.log_test("Predict Invalid Sequence", True, "Empty sequence handled correctly")
                    return True
                else:
                    self.log_test("Predict Invalid Sequence", False, "Empty sequence not handled properly")
                    return False
            elif response.status_code == 422:  # Validation error
                self.log_test("Predict Invalid Sequence", True, "Validation error returned for empty sequence")
                return True
            else:
                self.log_test("Predict Invalid Sequence", False, f"Unexpected status: {response.status_code}")
                return False
                
        except Exception as e:
            self.log_test("Predict Invalid Sequence", False, f"Error: {str(e)}")
            return False

    def test_history_endpoints(self) -> bool:
        """Test history save and retrieve endpoints"""
        try:
            # First, clear any existing history
            clear_response = requests.delete(f"{self.api_url}/history", timeout=10)
            
            # Create a test history entry
            test_entry = {
                "id": "test-entry-123",
                "timestamp": datetime.now().isoformat(),
                "sequence_h": "EVQLVESGGGLVQPGGSLRLSCAASGFNIKDTYIH",
                "sequence_l": None,
                "result_h": {
                    "sequence": "EVQLVESGGGLVQPGGSLRLSCAASGFNIKDTYIH",
                    "chain_type": "H",
                    "residues": [
                        {"position": 1, "amino_acid": "E", "score": 0.3, "is_paratope": False}
                    ],
                    "paratope_count": 0,
                    "total_residues": 1
                },
                "result_l": None,
                "paratope_count_h": 0,
                "paratope_count_l": 0
            }
            
            # Save history entry
            save_response = requests.post(
                f"{self.api_url}/history", 
                json=test_entry, 
                timeout=10,
                headers={"Content-Type": "application/json"}
            )
            
            if save_response.status_code != 200:
                self.log_test("History Save", False, f"Save failed with status: {save_response.status_code}")
                return False
            
            # Retrieve history
            get_response = requests.get(f"{self.api_url}/history", timeout=10)
            
            if get_response.status_code != 200:
                self.log_test("History Retrieve", False, f"Get failed with status: {get_response.status_code}")
                return False
            
            history = get_response.json()
            
            if not isinstance(history, list):
                self.log_test("History Retrieve", False, "History is not a list")
                return False
            
            # Check if our entry is in the history
            found_entry = None
            for entry in history:
                if entry.get("id") == "test-entry-123":
                    found_entry = entry
                    break
            
            if not found_entry:
                self.log_test("History Save/Retrieve", False, "Test entry not found in history")
                return False
            
            # Test delete specific entry
            delete_response = requests.delete(f"{self.api_url}/history/test-entry-123", timeout=10)
            
            if delete_response.status_code != 200:
                self.log_test("History Delete", False, f"Delete failed with status: {delete_response.status_code}")
                return False
            
            self.log_test("History Operations", True, "Save, retrieve, and delete operations successful")
            return True
            
        except Exception as e:
            self.log_test("History Operations", False, f"Error: {str(e)}")
            return False

    def test_batch_predict(self) -> bool:
        """Test batch prediction endpoint"""
        try:
            payload = {
                "sequences": [
                    {"sequence": "EVQLVESGGGLVQPGGSLRLSCAASGFNIKDTYIH", "chain_type": "H"},
                    {"sequence": "DIQMTQSPSSLSASVGDRVTITCRASQDVNTAVA", "chain_type": "L"}
                ]
            }
            
            response = requests.post(
                f"{self.api_url}/predict/batch", 
                json=payload, 
                timeout=30,
                headers={"Content-Type": "application/json"}
            )
            
            if response.status_code == 200:
                results = response.json()
                
                if not isinstance(results, list):
                    self.log_test("Batch Predict", False, "Results is not a list")
                    return False
                
                if len(results) != 2:
                    self.log_test("Batch Predict", False, f"Expected 2 results, got {len(results)}")
                    return False
                
                # Check that we got both H and L chain results
                chain_types = [r.get("chain_type") for r in results]
                if "H" not in chain_types or "L" not in chain_types:
                    self.log_test("Batch Predict", False, f"Missing chain types: {chain_types}")
                    return False
                
                self.log_test("Batch Predict", True, f"Batch prediction successful for {len(results)} sequences")
                return True
            else:
                self.log_test("Batch Predict", False, f"Status code: {response.status_code}")
                return False
                
        except Exception as e:
            self.log_test("Batch Predict", False, f"Error: {str(e)}")
            return False

    def run_all_tests(self) -> Dict[str, Any]:
        """Run all backend tests"""
        print("🧪 Starting ParaDeep Backend API Tests")
        print(f"🌐 Testing against: {self.base_url}")
        print("=" * 60)
        
        # Run tests in order
        tests = [
            self.test_health_endpoint,
            self.test_samples_endpoint,
            self.test_predict_endpoint,
            self.test_predict_light_chain,
            self.test_predict_invalid_sequence,
            self.test_batch_predict,
            self.test_history_endpoints
        ]
        
        for test in tests:
            test()
            print()
        
        # Summary
        print("=" * 60)
        print(f"📊 Test Summary: {self.tests_passed}/{self.tests_run} tests passed")
        
        if self.tests_passed == self.tests_run:
            print("🎉 All tests passed!")
        else:
            print(f"⚠️  {self.tests_run - self.tests_passed} tests failed")
        
        return {
            "total_tests": self.tests_run,
            "passed_tests": self.tests_passed,
            "success_rate": (self.tests_passed / self.tests_run * 100) if self.tests_run > 0 else 0,
            "test_results": self.test_results
        }

def main():
    """Main test runner"""
    tester = ParaDeepAPITester()
    results = tester.run_all_tests()
    
    # Return appropriate exit code
    return 0 if results["passed_tests"] == results["total_tests"] else 1

if __name__ == "__main__":
    sys.exit(main())