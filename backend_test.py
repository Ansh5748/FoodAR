import requests
import sys
import json
from datetime import datetime
import time

class FoodARAPITester:
    def __init__(self, base_url="https://foodar-menu.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.token = None
        self.user_id = None
        self.restaurant_id = None
        self.food_item_id = None
        self.qr_code_id = None
        self.tests_run = 0
        self.tests_passed = 0
        # --- Phase 4 additions ---
        self.last_response = None
        self.scene_template_id = None
        self.floor_id = None
        self.table_id = None
        self.session_token = None
        self.accept_online_bookings = True
        self.free_slot = None

    def run_test(self, name, method, endpoint, expected_status, data=None, headers=None):
        """Run a single API test"""
        url = f"{self.api_url}/{endpoint}"
        test_headers = {'Content-Type': 'application/json'}
        
        if self.token:
            test_headers['Authorization'] = f'Bearer {self.token}'
        
        if headers:
            test_headers.update(headers)

        self.tests_run += 1
        print(f"\n🔍 Testing {name}...")
        print(f"   URL: {url}")
        
        try:
            if method == 'GET':
                response = requests.get(url, headers=test_headers, timeout=10)
            elif method == 'POST':
                response = requests.post(url, json=data, headers=test_headers, timeout=10)
            elif method == 'PUT':
                response = requests.put(url, json=data, headers=test_headers, timeout=10)
            elif method == 'DELETE':
                response = requests.delete(url, headers=test_headers, timeout=10)

            self.last_response = response
            success = response.status_code == expected_status
            if success:
                self.tests_passed += 1
                print(f"✅ Passed - Status: {response.status_code}")
                try:
                    return success, response.json()
                except:
                    return success, {}
            else:
                print(f"❌ Failed - Expected {expected_status}, got {response.status_code}")
                try:
                    error_data = response.json()
                    print(f"   Error: {error_data}")
                except:
                    print(f"   Error: {response.text}")
                return False, {}

        except Exception as e:
            print(f"❌ Failed - Error: {str(e)}")
            return False, {}

    def test_user_registration(self):
        """Test user registration"""
        timestamp = datetime.now().strftime('%H%M%S')
        user_data = {
            "email": f"test_user_{timestamp}@foodar.com",
            "password": "TestPass123!",
            "name": f"Test User {timestamp}",
            "role": "restaurant_owner"
        }
        
        success, response = self.run_test(
            "User Registration",
            "POST",
            "auth/register",
            200,
            data=user_data
        )
        
        if success and 'access_token' in response:
            self.token = response['access_token']
            self.user_id = response['user']['id']
            print(f"   User ID: {self.user_id}")
            return True
        return False

    def test_user_login(self):
        """Test user login with existing credentials"""
        login_data = {
            "email": "test@foodar.com",
            "password": "password123"
        }
        
        success, response = self.run_test(
            "User Login",
            "POST", 
            "auth/login",
            200,
            data=login_data
        )
        
        if success and 'access_token' in response:
            self.token = response['access_token']
            self.user_id = response['user']['id']
            return True
        return False

    def test_get_current_user(self):
        """Test getting current user info"""
        success, response = self.run_test(
            "Get Current User",
            "GET",
            "auth/me",
            200
        )
        return success

    def test_create_restaurant(self):
        """Test creating a restaurant"""
        restaurant_data = {
            "name": f"Test Restaurant {datetime.now().strftime('%H%M%S')}",
            "description": "A test restaurant for FoodAR testing",
            "address": "123 Test Street, Test City",
            "phone": "+1234567890"
        }
        
        success, response = self.run_test(
            "Create Restaurant",
            "POST",
            "restaurants",
            200,
            data=restaurant_data
        )
        
        if success and 'id' in response:
            self.restaurant_id = response['id']
            print(f"   Restaurant ID: {self.restaurant_id}")
            return True
        return False

    def test_get_restaurants(self):
        """Test getting user restaurants"""
        success, response = self.run_test(
            "Get User Restaurants",
            "GET",
            "restaurants",
            200
        )
        
        if success and isinstance(response, list):
            print(f"   Found {len(response)} restaurants")
            if len(response) > 0 and not self.restaurant_id:
                self.restaurant_id = response[0]['id']
                print(f"   Using restaurant ID: {self.restaurant_id}")
        return success

    def test_create_food_item(self):
        """Test creating a food item"""
        if not self.restaurant_id:
            print("❌ No restaurant ID available for food item creation")
            return False
            
        food_data = {
            "name": f"Test Burger {datetime.now().strftime('%H%M%S')}",
            "description": "A delicious test burger with all the fixings",
            "price": 12.99,
            "category": "main_course",
            "preview_type": "3d_model",
            "preview_url": "/models/burger.glb"
        }
        
        success, response = self.run_test(
            "Create Food Item",
            "POST",
            f"restaurants/{self.restaurant_id}/food-items",
            200,
            data=food_data
        )
        
        if success and 'id' in response:
            self.food_item_id = response['id']
            self.qr_code_id = response.get('qr_code_id')
            print(f"   Food Item ID: {self.food_item_id}")
            print(f"   QR Code ID: {self.qr_code_id}")
            return True
        return False

    def test_get_food_items(self):
        """Test getting restaurant food items"""
        if not self.restaurant_id:
            print("❌ No restaurant ID available")
            return False
            
        success, response = self.run_test(
            "Get Restaurant Food Items",
            "GET",
            f"restaurants/{self.restaurant_id}/food-items",
            200
        )
        
        if success and isinstance(response, list):
            print(f"   Found {len(response)} food items")
            if len(response) > 0 and not self.food_item_id:
                self.food_item_id = response[0]['id']
                print(f"   Using food item ID: {self.food_item_id}")
        return success

    def test_get_food_item_public(self):
        """Test public food item endpoint for AR viewer"""
        if not self.food_item_id:
            print("❌ No food item ID available")
            return False
            
        success, response = self.run_test(
            "Get Food Item (Public)",
            "GET",
            f"food-items/{self.food_item_id}",
            200
        )
        
        if success:
            print(f"   Food Item: {response.get('food_item', {}).get('name', 'Unknown')}")
            print(f"   Restaurant: {response.get('restaurant', {}).get('name', 'Unknown')}")
        return success

    def test_get_qr_code(self):
        """Test getting QR code for food item"""
        if not self.food_item_id:
            print("❌ No food item ID available")
            return False
            
        success, response = self.run_test(
            "Get QR Code",
            "GET",
            f"qr-codes/{self.food_item_id}",
            200
        )
        
        if success:
            print(f"   QR Data: {response.get('qr_data', 'Unknown')}")
            print(f"   Scan Count: {response.get('scan_count', 0)}")
        return success

    def test_food_library(self):
        """Test food library endpoint"""
        success, response = self.run_test(
            "Get Food Library",
            "GET",
            "food-library",
            200
        )
        
        if success and isinstance(response, list):
            print(f"   Found {len(response)} library items")
            categories = set(item.get('category') for item in response)
            print(f"   Categories: {', '.join(categories)}")
        return success

    def test_food_library_search(self):
        """Test food library with search"""
        success, response = self.run_test(
            "Search Food Library",
            "GET",
            "food-library?category=main_course&search=pizza",
            200
        )
        
        if success and isinstance(response, list):
            print(f"   Found {len(response)} items matching search")
        return success

    def test_track_qr_scan(self):
        """Test QR scan tracking"""
        if not self.food_item_id or not self.qr_code_id:
            print("❌ No food item or QR code ID available")
            return False
            
        success, response = self.run_test(
            "Track QR Scan",
            "POST",
            f"analytics/scan?food_item_id={self.food_item_id}&qr_code_id={self.qr_code_id}&user_agent=TestAgent",
            200
        )
        return success

    def test_restaurant_analytics(self):
        """Test restaurant analytics"""
        if not self.restaurant_id:
            print("❌ No restaurant ID available")
            return False
            
        success, response = self.run_test(
            "Get Restaurant Analytics",
            "GET",
            f"analytics/restaurant/{self.restaurant_id}",
            200
        )
        
        if success:
            print(f"   Total Scans: {response.get('total_scans', 0)}")
            print(f"   Total Food Items: {response.get('total_food_items', 0)}")
        return success

    # ==== Phase 4: setup (floor + bookable table used by booking / service flows) ====
    def test_setup_floor_and_table(self):
        """Create a floor and one table to back the booking + service-call tests."""
        if not self.restaurant_id:
            print("⏭️  Skipped - no restaurant available")
            return False

        floor_data = {
            "restaurant_id": self.restaurant_id,
            "name": f"Test Floor {datetime.now().strftime('%H%M%S')}",
            "level": 0
        }
        success, response = self.run_test(
            "Create Floor",
            "POST",
            f"v2/restaurants/{self.restaurant_id}/floors",
            200,
            data=floor_data
        )
        if not (success and response.get('id')):
            print("⏭️  Skipping table creation - floor was not created")
            return False
        self.floor_id = response['id']
        print(f"   Floor ID: {self.floor_id}")

        table_data = {
            "restaurant_id": self.restaurant_id,
            "floor_id": self.floor_id,
            "label": f"T{datetime.now().strftime('%H%M%S')}",
            "min_seats": 2,
            "max_seats": 4,
            "status": "free"
        }
        success, response = self.run_test(
            "Create Table",
            "POST",
            f"v2/restaurants/{self.restaurant_id}/tables",
            200,
            data=table_data
        )
        if success and response.get('id'):
            self.table_id = response['id']
            print(f"   Table ID: {self.table_id}")
            return True
        return False

    # ==== Phase 4: 3D scene API ====
    def test_scene_templates(self):
        """Template gallery must return a non-empty template list."""
        success, response = self.run_test(
            "Scene Templates",
            "GET",
            "v2/scene/templates",
            200
        )
        if not success:
            return False
        templates = response.get('templates') or []
        print(f"   Found {len(templates)} templates")
        if templates:
            self.scene_template_id = templates[0].get('id')
            print(f"   Using template: {self.scene_template_id}")
        if not templates:
            print("❌ template list is empty")
        return bool(templates)

    def test_save_scene_slot1(self):
        """Save a scene into slot_1 (auto-activates on the first save)."""
        if not self.restaurant_id or not self.scene_template_id:
            print("⏭️  Skipped - no restaurant/template available")
            return False
        scene_data = {
            "template_id": self.scene_template_id,
            "slot": "slot_1",
            "mark_active": True
        }
        success, response = self.run_test(
            "Save Scene (slot_1)",
            "POST",
            f"v2/restaurants/{self.restaurant_id}/scenes",
            200,
            data=scene_data
        )
        if success:
            summary = response.get('summary', {})
            print(f"   Slot: {summary.get('slot')} active={summary.get('active_for_guests')}")
        return success

    def test_list_scenes(self):
        """Slot listing shows slot_1 filled and (auto) active."""
        if not self.restaurant_id:
            print("⏭️  Skipped - no restaurant available")
            return False
        success, response = self.run_test(
            "List Scene Slots",
            "GET",
            f"v2/restaurants/{self.restaurant_id}/scenes",
            200
        )
        if not success:
            return False
        slots = {s.get('slot'): s for s in (response.get('slots') or [])}
        slot1 = slots.get('slot_1') or {}
        print(f"   active_slot={response.get('active_slot')} slot_1_active={slot1.get('active_for_guests')}")
        filled = (not slot1.get('empty')) and bool(slot1.get('active_for_guests'))
        if not filled:
            print("❌ slot_1 is not filled/active")
        return filled

    def test_public_active_scene(self):
        """Public active-scene returns the scene graph including a catalog."""
        if not self.restaurant_id:
            print("⏭️  Skipped - no restaurant available")
            return False
        success, response = self.run_test(
            "Public Active Scene",
            "GET",
            f"v2/public/restaurants/{self.restaurant_id}/active-scene",
            200
        )
        if not success:
            return False
        scene = response.get('scene') or {}
        has_catalog = 'catalog' in scene
        print(f"   slot={response.get('slot')} catalog_size={len(scene.get('catalog') or [])}")
        if not has_catalog:
            print("❌ active scene graph has no catalog")
        return has_catalog

    # ==== Phase 4 (v2 upgrade): slot normalisation / preview / switching ====
    def test_scene_slot_normalization(self):
        """`slot_1` / `1` / `slot-2` all canonicalise while genuine junk still 400s."""
        if not self.restaurant_id or not self.scene_template_id:
            print("⏭️  Skipped - no restaurant/template available")
            return False
        self.tests_run += 1
        print("\n🔍 Testing Scene Slot Normalisation...")
        base = f"{self.api_url}/v2/restaurants/{self.restaurant_id}/scenes"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {self.token}"}
        problems = []
        try:
            # Numeric "1" must land in canonical slot_1 (previously 400 "Invalid slot").
            r1 = requests.post(base, json={"template_id": self.scene_template_id, "slot": "1"}, headers=headers, timeout=10)
            print(f"   POST slot='1' -> {r1.status_code}")
            if r1.status_code != 200:
                problems.append(f"numeric slot -> {r1.status_code}")
            elif (r1.json().get("scene") or {}).get("slot") != "slot_1":
                problems.append("numeric slot did not resolve to slot_1")
            # Cosmetic "slot-2" must resolve; 404 (empty) is fine, 400 is not.
            r2 = requests.get(f"{base}/slot-2", headers=headers, timeout=10)
            print(f"   GET slot='slot-2' -> {r2.status_code}")
            if r2.status_code == 400:
                problems.append("'slot-2' rejected as invalid")
            # Genuine junk is still rejected.
            r3 = requests.get(f"{base}/not-a-slot", headers=headers, timeout=10)
            print(f"   GET slot='not-a-slot' -> {r3.status_code}")
            if r3.status_code != 400:
                problems.append(f"junk slot expected 400, got {r3.status_code}")
        except Exception as e:
            print(f"❌ request error: {e}")
            return False
        if problems:
            print("❌ " + "; ".join(problems))
            return False
        self.tests_passed += 1
        print("✅ Passed - slots normalise consistently")
        return True

    def test_scene_preview(self):
        """'Generate Preview' must return a scene graph, never 'Invalid slot'."""
        if not self.restaurant_id or not self.scene_template_id:
            print("⏭️  Skipped - no restaurant/template available")
            return False
        success, response = self.run_test(
            "Generate Preview",
            "GET",
            f"v2/restaurants/{self.restaurant_id}/scenes/preview?template_id={self.scene_template_id}&tables=14&seats_per_table=4",
            200
        )
        if not success:
            return False
        scene = response.get('scene') or {}
        props = scene.get('props') or []
        print(f"   template={scene.get('template_id')} props={len(props)} catalog={len(scene.get('catalog') or [])}")
        if not props:
            print("❌ preview scene has no props")
            return False
        return True

    def test_preview_fresh_restaurant(self):
        """A brand-new restaurant auto-seeds slot_1 and previews cleanly (zero setup)."""
        success, response = self.run_test(
            "Create Fresh Restaurant",
            "POST",
            "restaurants",
            200,
            data={"name": f"Fresh {datetime.now().strftime('%H%M%S')}", "description": "fresh venue"}
        )
        if not success or not response.get('id'):
            return False
        fresh_id = response['id']
        ok, listing = self.run_test(
            "Fresh Restaurant Scene Slots",
            "GET",
            f"v2/restaurants/{fresh_id}/scenes",
            200
        )
        if not ok:
            return False
        slots = {s.get('slot'): s for s in (listing.get('slots') or [])}
        print(f"   fresh active_slot={listing.get('active_slot')} slot_1_empty={slots.get('slot_1', {}).get('empty')}")
        if set(slots) != {"slot_1", "slot_2"} or slots.get('slot_1', {}).get('empty'):
            print("❌ fresh restaurant did not auto-seed slot_1")
            return False
        ok2, _ = self.run_test(
            "Fresh Restaurant Preview",
            "GET",
            f"v2/restaurants/{fresh_id}/scenes/preview?template_id={self.scene_template_id}",
            200
        )
        return bool(ok2)

    def test_active_slot_switching(self):
        """Saving/activating the other slot flips the guest-facing scene."""
        if not self.restaurant_id or not self.scene_template_id:
            print("⏭️  Skipped - no restaurant/template available")
            return False
        ok, _ = self.run_test(
            "Save Scene (slot_2)",
            "POST",
            f"v2/restaurants/{self.restaurant_id}/scenes",
            200,
            data={"template_id": self.scene_template_id, "slot": "slot_2", "name": "Alt layout"}
        )
        if not ok:
            return False
        ok, _ = self.run_test(
            "Activate slot_2",
            "POST",
            f"v2/restaurants/{self.restaurant_id}/scenes/slot_2/activate",
            200
        )
        if not ok:
            return False
        ok, listing = self.run_test(
            "List Scene Slots (after switch)",
            "GET",
            f"v2/restaurants/{self.restaurant_id}/scenes",
            200
        )
        if not ok:
            return False
        print(f"   active_slot now={listing.get('active_slot')}")
        if listing.get('active_slot') != "slot_2":
            print("❌ active slot did not switch to slot_2")
            return False
        pub_ok, pub = self.run_test(
            "Public Active Scene (slot_2)",
            "GET",
            f"v2/public/restaurants/{self.restaurant_id}/active-scene",
            200
        )
        if pub_ok and pub.get('slot') != "slot_2":
            print(f"❌ public scene slot={pub.get('slot')} expected slot_2")
            return False
        # Restore slot_1 as the live scene so later tests keep their baseline.
        self.run_test(
            "Restore slot_1",
            "POST",
            f"v2/restaurants/{self.restaurant_id}/scenes/slot_1/activate",
            200
        )
        return bool(pub_ok)

    def test_template_generation_counts(self):
        """The parametric generator ships 50-60 templates split across both vibes."""
        success, response = self.run_test(
            "Template Counts",
            "GET",
            "v2/scene/templates",
            200
        )
        if not success:
            return False
        templates = response.get('templates') or []
        cats = {}
        for t in templates:
            cats[t.get('category')] = cats.get(t.get('category'), 0) + 1
        print(f"   {len(templates)} templates · by category {cats}")
        problems = []
        if not (50 <= len(templates) <= 60):
            problems.append(f"expected 50-60 templates, got {len(templates)}")
        if cats.get('restaurant', 0) < 20:
            problems.append(f"only {cats.get('restaurant', 0)} restaurant templates")
        if cats.get('bar', 0) < 20:
            problems.append(f"only {cats.get('bar', 0)} bar templates")
        if problems:
            print("❌ " + "; ".join(problems))
            return False
        return True

    def test_prop_catalog_variants(self):
        """100+ catalog objects; the major categories each expose 20+ variants."""
        success, response = self.run_test(
            "Prop Catalog",
            "GET",
            "v2/scene/props",
            200
        )
        if not success:
            return False
        total = response.get('count') or len(response.get('props') or [])
        by_group = {}
        for p in response.get('props') or []:
            by_group[p.get('category')] = by_group.get(p.get('category'), 0) + 1
        print(f"   {total} props across {len(response.get('groups') or [])} groups")
        major = {
            "seating": "Seating",
            "sofa": "Sofas & Sectionals",
            "tables": "Tables & Counters",
            "canopy": "Curtains, Shades & Canopies",
            "architecture": "Architecture & Shells",
        }
        problems = []
        if total < 100:
            problems.append(f"expected 100+ props, got {total}")
        for g, label in major.items():
            if by_group.get(g, 0) < 20:
                problems.append(f"{label} has only {by_group.get(g, 0)} variants")
        if problems:
            print("❌ " + "; ".join(problems))
            return False
        print("   major variants: " + ", ".join(f"{g}={by_group.get(g, 0)}" for g in major))
        return True

    def test_heatmap_export(self):
        """3D floor heatmap + CSV export respond 200."""
        if not self.restaurant_id:
            print("⏭️  Skipped - no restaurant available")
            return False
        ok, response = self.run_test(
            "Floor Heatmap",
            "GET",
            f"v2/restaurants/{self.restaurant_id}/analytics/heatmap?days=30",
            200
        )
        if not ok:
            return False
        print(f"   heatmap tables={len(response.get('tables') or [])}")
        ok2, _ = self.run_test(
            "Floor Heatmap CSV",
            "GET",
            f"v2/restaurants/{self.restaurant_id}/analytics/heatmap.csv?days=30",
            200
        )
        return bool(ok2)

    def test_websocket_reconnect(self):
        """`/ws/{restaurant_id}` accepts a connection and reconnects cleanly."""
        if not self.restaurant_id:
            print("⏭️  Skipped - no restaurant available")
            return False
        try:
            from websockets.sync.client import connect as ws_connect
        except Exception:
            print("⏭️  Skipped - websockets library unavailable")
            return True
        self.tests_run += 1
        print("\n🔍 Testing WebSocket Reconnect...")
        ws_base = self.base_url.replace("https://", "wss://").replace("http://", "ws://")
        url = f"{ws_base}/ws/{self.restaurant_id}"
        try:
            # First connection.
            with ws_connect(url, open_timeout=10, close_timeout=5) as ws:
                ws.recv(timeout=5)  # server 'ready' envelope
            # Reconnect to the same room.
            with ws_connect(url, open_timeout=10, close_timeout=5) as ws2:
                ws2.recv(timeout=5)
        except Exception as e:
            print(f"❌ websocket error: {e}")
            return False
        self.tests_passed += 1
        print("✅ Passed - websocket connects and reconnects")
        return True

    # ==== Phase 4: analytics / reports ====
    def test_analytics_summary(self):
        """Live dashboard summary exposes all required badge fields."""
        if not self.restaurant_id:
            print("⏭️  Skipped - no restaurant available")
            return False
        success, response = self.run_test(
            "Analytics Summary",
            "GET",
            f"v2/restaurants/{self.restaurant_id}/analytics/summary",
            200
        )
        if not success:
            return False
        required = [
            "open_tables", "total_tables", "active_orders", "pending_calls",
            "today_revenue", "currency_symbol", "active_scene_slot"
        ]
        missing = [k for k in required if k not in response]
        print("   badges: " + ", ".join(f"{k}={response.get(k)}" for k in required))
        if missing:
            print(f"❌ missing badge fields: {missing}")
        return not missing

    def test_z_report(self):
        """End-of-Day Z-report returns 200."""
        if not self.restaurant_id:
            print("⏭️  Skipped - no restaurant available")
            return False
        success, response = self.run_test(
            "Z-Report",
            "GET",
            f"v2/restaurants/{self.restaurant_id}/reports/z-report",
            200
        )
        if success:
            print(f"   business_date={response.get('business_date')} gross_sales={response.get('gross_sales')}")
        return success

    def test_z_report_csv(self):
        """Z-report CSV export returns 200 with a text/csv content type."""
        if not self.restaurant_id:
            print("⏭️  Skipped - no restaurant available")
            return False
        success, _ = self.run_test(
            "Z-Report CSV",
            "GET",
            f"v2/restaurants/{self.restaurant_id}/reports/z-report.csv",
            200
        )
        if not success:
            return False
        content_type = ""
        if self.last_response is not None:
            content_type = self.last_response.headers.get("Content-Type", "")
        print(f"   Content-Type: {content_type}")
        if "text/csv" not in content_type:
            print("❌ expected a text/csv content type")
            return False
        return True

    # ==== Phase 4: public bookings ====
    def test_public_booking_settings(self):
        """Public booking settings returns 200 and the online-booking flag."""
        if not self.restaurant_id:
            print("⏭️  Skipped - no restaurant available")
            return False
        success, response = self.run_test(
            "Public Booking Settings",
            "GET",
            f"v2/public/restaurants/{self.restaurant_id}/booking-settings",
            200
        )
        if success:
            self.accept_online_bookings = bool(response.get('accept_online_bookings', True))
            print(f"   accept_online_bookings={self.accept_online_bookings}")
        return success

    def test_public_availability(self):
        """Availability returns 200 with a slots list; remember a free table+slot."""
        if not self.restaurant_id:
            print("⏭️  Skipped - no restaurant available")
            return False
        success, response = self.run_test(
            "Public Availability",
            "GET",
            f"v2/public/restaurants/{self.restaurant_id}/availability?date=&party_size=2",
            200
        )
        if not success:
            return False
        slots = response.get('slots') or []
        print(f"   {len(slots)} slots, {response.get('table_count')} tables")
        self.free_slot = None
        for slot in slots:
            tables = slot.get('available_tables') or []
            if tables and not slot.get('is_past'):
                self.free_slot = {"slot_start": slot.get('start'), "table_id": tables[0].get('table_id')}
                break
        if self.free_slot:
            print(f"   free table+slot: {self.free_slot}")
        return isinstance(slots, list)

    def test_double_booking_guard(self):
        """Atomic hold: a second hold for the same table+slot must be rejected (409)."""
        if not self.restaurant_id:
            print("⏭️  Skipped - no restaurant available")
            return False
        if not self.accept_online_bookings:
            print("⏭️  Skipped - online bookings are disabled")
            return False
        if not self.free_slot:
            print("⏭️  Skipped - no free table/slot available for booking")
            return False

        hold_data = {
            "table_id": self.free_slot["table_id"],
            "slot_start": self.free_slot["slot_start"],
            "party_size": 2,
            "guest_name": "Double Book Test"
        }
        success, response = self.run_test(
            "Booking Hold (first)",
            "POST",
            f"v2/public/restaurants/{self.restaurant_id}/bookings/hold",
            200,
            data=hold_data
        )
        if not success:
            print("⏭️  Skipped - first hold could not be created")
            return False
        print(f"   hold booking_id={response.get('booking_id')} expires={response.get('hold_expires_at')}")

        rejected, _ = self.run_test(
            "Booking Hold (duplicate -> 409)",
            "POST",
            f"v2/public/restaurants/{self.restaurant_id}/bookings/hold",
            409,
            data=hold_data
        )
        return rejected

    # ==== Phase 4: RBAC / auth ====
    def test_protected_endpoint_auth(self):
        """Protected v2 endpoint: 401 without/invalid token, 200 with owner token."""
        if not self.restaurant_id:
            print("⏭️  Skipped - no restaurant available")
            return False

        saved_token = self.token

        # 1) No token -> 401
        self.token = None
        anon_ok, _ = self.run_test(
            "Protected Endpoint (no token -> 401)",
            "GET",
            f"v2/restaurants/{self.restaurant_id}/guests",
            401
        )

        # 2) Invalid token -> 401 (immediate revocation: stale/invalid tokens rejected)
        self.token = saved_token
        invalid_ok, _ = self.run_test(
            "Protected Endpoint (invalid token -> 401)",
            "GET",
            f"v2/restaurants/{self.restaurant_id}/guests",
            401,
            headers={"Authorization": "Bearer invalid.token.value"}
        )

        # 3) Owner token -> 200
        self.token = saved_token
        owner_ok, _ = self.run_test(
            "Protected Endpoint (owner token -> 200)",
            "GET",
            f"v2/restaurants/{self.restaurant_id}/guests",
            200
        )

        self.token = saved_token
        return anon_ok and invalid_ok and owner_ok

    # ==== Phase 4: service calls & table lifecycle ====
    def test_service_call_and_table_flow(self):
        """Session -> call waiter (429 on repeat) -> order -> view bill."""
        if not self.restaurant_id or not self.table_id:
            print("⏭️  Skipped - no table available")
            return False

        # 1) Open (or resume) the public table session
        success, response = self.run_test(
            "Open Table Session",
            "POST",
            f"v2/public/tables/{self.table_id}/session",
            200,
            data={"party_size": 2}
        )
        if not success or not response.get('token'):
            print("⏭️  Skipped - could not open table session")
            return False
        self.session_token = response['token']
        token = self.session_token

        # 2) First call waiter -> 200
        call_ok, _ = self.run_test(
            "Call Waiter (water)",
            "POST",
            f"v2/public/tables/session/{token}/call",
            200,
            data={"type": "water"}
        )

        # 3) Immediate repeat -> 429 (60s cooldown proves rate limiting)
        repeat_ok, _ = self.run_test(
            "Call Waiter (repeat -> 429 cooldown)",
            "POST",
            f"v2/public/tables/session/{token}/call",
            429,
            data={"type": "water"}
        )

        # 4) Place an order with one public-menu line -> 200
        order_ok = True
        if self.food_item_id:
            order_ok, _ = self.run_test(
                "Place Guest Order",
                "POST",
                f"v2/public/tables/session/{token}/orders",
                200,
                data={"lines": [{"food_item_id": self.food_item_id, "quantity": 1}]}
            )
        else:
            print("⏭️  Skipped order placement - no food item available")

        # 5) View the running bill -> 200
        bill_ok, _ = self.run_test(
            "View Guest Bill",
            "GET",
            f"v2/public/tables/session/{token}/bill",
            200
        )

        return call_ok and repeat_ok and order_ok and bill_ok

    def test_dynamic_booking_slots_v2(self):
        """Verify 10:00-22:00 1-hr default slots show available on empty dates."""
        if not self.restaurant_id:
            return False
        ok_s, settings = self.run_test(
            "V2 Default Booking Settings (10:00-22:00, 60m)",
            "GET",
            f"v2/public/restaurants/{self.restaurant_id}/booking-settings",
            200,
        )
        ok_a, avail = self.run_test(
            "V2 Dynamic Availability (empty future date)",
            "GET",
            f"v2/public/restaurants/{self.restaurant_id}/availability?date=2099-01-15&party_size=2",
            200,
        )
        slots = (avail or {}).get("slots") or []
        all_open = bool(slots) and all(s.get("available_count", 0) > 0 for s in slots)
        labels = [s.get("label") for s in slots]
        hours_ok = ("10:00" in labels and "21:00" in labels) if slots else False
        if not all_open or not hours_ok:
            print(f"   ❌ Unexpected slots: open_all={all_open}, hours_ok={hours_ok}, labels={labels}")
        return ok_s and ok_a and all_open and hours_ok

    def test_multifloor_footprints_reception_v2(self):
        """Verify 2/3 floor generation, staircases, elevator, footprints, left reception, and 100+ props."""
        if not self.restaurant_id:
            return False
        ok_p, props_res = self.run_test(
            "V2 Prop Catalog (include_parts=true)",
            "GET",
            "v2/scene/props?include_parts=true",
            200,
        )
        prop_count = (props_res or {}).get("count", 0)
        ok_2, prev2 = self.run_test(
            "V2 2-Floor Scene Preview",
            "GET",
            f"v2/restaurants/{self.restaurant_id}/scenes/preview?template_id=container_cafe&floors=2",
            200,
        )
        ok_3, prev3 = self.run_test(
            "V2 3-Floor Scene Preview",
            "GET",
            f"v2/restaurants/{self.restaurant_id}/scenes/preview?template_id=rooftop_bar&floors=3",
            200,
        )
        s2 = (prev2 or {}).get("scene") or {}
        s3 = (prev3 or {}).get("scene") or {}
        valid_2 = len(s2.get("floors") or []) == 2 and len(s2.get("stairs") or []) >= 1
        valid_3 = len(s3.get("floors") or []) == 3 and len(s3.get("stairs") or []) >= 2 and bool(s3.get("elevator"))
        valid_rec = (s3.get("reception") or {}).get("side") == "left" and (s3.get("reception") or {}).get("position", {}).get("x", 0) < 0
        valid_fp = s2.get("footprint") == "container_stack" and s3.get("footprint") == "terraced_rooftop"
        return ok_p and prop_count >= 100 and ok_2 and ok_3 and valid_2 and valid_3 and valid_rec and valid_fp

def main():
    print("🚀 Starting DishLook Backend API Tests")
    print("=" * 50)
    
    tester = FoodARAPITester()
    
    # Test sequence
    tests = [
        ("User Registration", tester.test_user_registration),
        ("Get Current User", tester.test_get_current_user),
        ("Create Restaurant", tester.test_create_restaurant),
        ("Get Restaurants", tester.test_get_restaurants),
        ("Create Food Item", tester.test_create_food_item),
        ("Get Food Items", tester.test_get_food_items),
        ("Get Food Item (Public)", tester.test_get_food_item_public),
        ("Get QR Code", tester.test_get_qr_code),
        ("Food Library", tester.test_food_library),
        ("Food Library Search", tester.test_food_library_search),
        ("Track QR Scan", tester.test_track_qr_scan),
        ("Restaurant Analytics", tester.test_restaurant_analytics),
        # --- Phase 4 (additive) ---
        ("Setup Floor & Table", tester.test_setup_floor_and_table),
        ("Scene Templates", tester.test_scene_templates),
        ("Save Scene (slot_1)", tester.test_save_scene_slot1),
        ("List Scene Slots", tester.test_list_scenes),
        ("Public Active Scene", tester.test_public_active_scene),
        # --- v2 upgrade (additive): slot fix / preview / templates / perf ---
        ("Scene Slot Normalisation", tester.test_scene_slot_normalization),
        ("Generate Preview", tester.test_scene_preview),
        ("Preview on Fresh Restaurant", tester.test_preview_fresh_restaurant),
        ("Active Slot Switching", tester.test_active_slot_switching),
        ("Template Generation Counts", tester.test_template_generation_counts),
        ("Prop Catalog Variants", tester.test_prop_catalog_variants),
        ("V2 Dynamic Booking Slots", tester.test_dynamic_booking_slots_v2),
        ("V2 Multi-Floor & Footprints", tester.test_multifloor_footprints_reception_v2),
        ("Floor Heatmap Export", tester.test_heatmap_export),
        ("WebSocket Reconnect", tester.test_websocket_reconnect),
        ("Analytics Summary", tester.test_analytics_summary),
        ("Z-Report", tester.test_z_report),
        ("Z-Report CSV", tester.test_z_report_csv),
        ("Public Booking Settings", tester.test_public_booking_settings),
        ("Public Availability", tester.test_public_availability),
        ("Double-Booking Guard", tester.test_double_booking_guard),
        ("Protected Endpoint Auth", tester.test_protected_endpoint_auth),
        ("Service Call & Table Flow", tester.test_service_call_and_table_flow),
    ]
    
    # Run all tests
    for test_name, test_func in tests:
        try:
            test_func()
            time.sleep(0.5)  # Small delay between tests
        except Exception as e:
            print(f"❌ {test_name} failed with exception: {str(e)}")
    
    # Print final results
    print("\n" + "=" * 50)
    print(f"📊 Final Results: {tester.tests_passed}/{tester.tests_run} tests passed")
    
    if tester.tests_passed == tester.tests_run:
        print("🎉 All backend tests passed!")
        return 0
    else:
        print(f"⚠️  {tester.tests_run - tester.tests_passed} tests failed")
        return 1

if __name__ == "__main__":
    sys.exit(main())