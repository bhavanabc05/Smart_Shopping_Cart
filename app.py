from flask import Flask, render_template, jsonify, request
import serial
import threading
import time
import csv
import json
import difflib
import os
from datetime import datetime

app = Flask(__name__)

# --- PRODUCT CATALOG FOR INDOOR NAVIGATION ---
PRODUCT_CATALOG_PATH = os.path.join(os.path.dirname(__file__), "product_catalog.json")
with open(PRODUCT_CATALOG_PATH, "r") as f:
    PRODUCT_CATALOG = json.load(f)

for p in PRODUCT_CATALOG:
    if "stock" not in p:
        p["stock"] = 15

AISLE_MAP = {
    1: {"x": 60, "y": 72, "section": "Beverages"},
    2: {"x": 170, "y": 72, "section": "Snacks & Chips"},
    3: {"x": 280, "y": 72, "section": "Breakfast & Cereals"},
    4: {"x": 60, "y": 192, "section": "Dairy & Chilled"},
    5: {"x": 170, "y": 192, "section": "Staples & Cooking"},
    6: {"x": 280, "y": 192, "section": "Personal Care"},
}

# --- SETUP ARDUINO ---
ARDUINO_PORT = "COM3" # Check your port!
try:
    ser = serial.Serial(ARDUINO_PORT, 9600, timeout=0.1)
except:
    print(f"Could not connect to {ARDUINO_PORT}.")

state = {"total": 0, "mode": "SCAN TO ADD", "items": []}

# --- HELP DESK STATE ---
active_help_requests = []
help_request_id = 0

def read_arduino():
    global state
    pending_item = None # NEW: A temporary holding zone for items
    
    while True:
        try:
            if ser.in_waiting > 0:
                line = ser.readline().decode('utf-8', errors='ignore').strip()
                
                if "ADDED:" in line:
                    item = line.split("ADDED: ")[1]
                    # Hold the item, don't update the app yet!
                    pending_item = {"type": "add", "text": item}
                    
                elif "REMOVED:" in line:
                    item = line.split("REMOVED: ")[1]
                    # Hold the item, don't update the app yet!
                    pending_item = {"type": "remove", "text": item}
                    
                elif ">>> TOTAL BILL:" in line:
                    # The total has arrived! 
                    state["total"] = line.split(">>> TOTAL BILL: ")[1].split(" Rs")[0]
                    
                    # NOW push both the item and the total to the app at the same time
                    if pending_item:
                        state["items"].insert(0, pending_item)
                        pending_item = None
                        
                elif "[MODE: ADD ITEM]" in line:
                    state["mode"] = "SCAN TO ADD"
                    
                elif "[MODE: REMOVE ITEM]" in line:
                    state["mode"] = "SCAN TO REMOVE"
                    
                elif "Resetting" in line:
                    state = {"total": 0, "mode": "SCAN TO ADD", "items": []}
                    pending_item = None
        except:
            pass
        time.sleep(0.05) # Sped up slightly for smoother reading

threading.Thread(target=read_arduino, daemon=True).start()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/data')
def data():
    return jsonify(state)

@app.route('/command/<cmd>')
def command(cmd):
    try:
        ser.write(cmd.encode('utf-8'))
        return jsonify({"status": "success"})
    except:
        return jsonify({"status": "error"})

# --- INDOOR NAVIGATION ROUTES ---
@app.route('/api/products')
def api_products():
    return jsonify(PRODUCT_CATALOG)

@app.route('/api/navigate')
def api_navigate():
    q = request.args.get('q', '').strip()
    if not q:
        return jsonify({"found": False, "message": "No query provided"})

    filler = {'where', 'is', 'the', 'find', 'show', 'me', 'can', 'i', 'get', 'do', 'have', 'in', 'at', 'tell', 'locate', 'search', 'for', 'an', 'a', 'some', 'please'}
    words = [w.lower() for w in q.split() if w.lower() not in filler]
    query = ' '.join(words)

    if not query:
        return jsonify({"found": False, "message": "Please specify a product name"})

    # Step 1: try substring match (handles "green" -> "Green Tea", "oat" -> "Organic Oats")
    match = None
    for p in PRODUCT_CATALOG:
        if query.lower() in p['name'].lower():
            match = p
            break

    # Step 2: fallback to fuzzy match with higher cutoff to avoid false positives
    if not match:
        names = [p['name'] for p in PRODUCT_CATALOG]
        fuzzy = difflib.get_close_matches(query, names, n=1, cutoff=0.6)
        if fuzzy:
            match = next(p for p in PRODUCT_CATALOG if p['name'] == fuzzy[0])

    if match:
        aisle_data = AISLE_MAP[match['aisle']]
        return jsonify({
            "found": True,
            "product": match['name'],
            "aisle": match['aisle'],
            "section": match['section'],
            "price": match['price'],
            "coords": {"x": aisle_data["x"], "y": aisle_data["y"]}
        })

    return jsonify({"found": False, "message": f"Could not find '{q}'. Try a different product name."})

# --- NEW: EXCEL/CSV ANALYTICS ROUTE ---
# --- EXCEL/CSV ANALYTICS & INVENTORY ROUTE ---
@app.route('/log_checkout')
def log_checkout():
    if int(state["total"]) > 0:
        # 1. Log the sale to CSV
        with open("Store_Sales_Database.csv", "a", newline="") as file:
            writer = csv.writer(file)
            writer.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), f"Rs {state['total']}", f"{len(state['items'])} items scanned"])
        
        # 2. Smart Inventory Deduction
        # Calculate exactly what the customer kept (Adds minus Removes)
        purchased_items = {}
        for item in state["items"]:
            item_name = item["text"].split(" | ")[0]
            if item["type"] == "add":
                purchased_items[item_name] = purchased_items.get(item_name, 0) + 1
            elif item["type"] == "remove":
                purchased_items[item_name] = purchased_items.get(item_name, 0) - 1
        
        # Deduct the net purchases from the warehouse
        for name, qty in purchased_items.items():
            if qty > 0:
                for p in PRODUCT_CATALOG:
                    if p["name"] == name:
                        p["stock"] -= qty
                        if p["stock"] < 0: p["stock"] = 0 # Prevent negative stock

    return jsonify({"status": "logged"})

# --- NEW: LIVE INVENTORY API ---
@app.route('/api/inventory')
def api_inventory():
    return jsonify(PRODUCT_CATALOG)

# --- NEW: STORE MANAGER DASHBOARD ROUTES ---
@app.route('/admin')
def admin():
    return render_template('admin.html')

@app.route('/api/sales')
def api_sales():
    sales_data = []
    try:
        # Read the CSV file we've been saving checkouts to
        with open("Store_Sales_Database.csv", "r") as file:
            reader = csv.reader(file)
            for row in reader:
                if len(row) >= 3:
                    # row format: ['2023-10-27 10:00:00', 'Rs 1500', '5 items scanned']
                    try:
                        sales_data.append({
                            "timestamp": row[0],
                            "revenue": int(row[1].replace('Rs ', '')),
                            "items": int(row[2].split()[0])
                        })
                    except:
                        pass # Skip broken rows
    except FileNotFoundError:
        pass # File doesn't exist yet
    return jsonify(sales_data)

# --- NEW: RESTOCK API ---
# --- UPGRADED: CUSTOM RESTOCK API ---
@app.route('/api/restock', methods=['POST'])
def api_restock():
    data = request.get_json()
    product_name = data.get("product_name")
    
    # Grab the amount the manager typed in (default to 10 if something goes wrong)
    added_amount = int(data.get("amount", 10)) 
    
    # Find the product and ADD the new stock to the current stock
    for p in PRODUCT_CATALOG:
        if p["name"] == product_name:
            p["stock"] += added_amount
            return jsonify({"status": "success", "new_stock": p["stock"]})
            
    return jsonify({"status": "error"}), 404

# --- NEW: CUSTOMER ASSISTANCE ROUTES ---
@app.route('/api/request_help', methods=['POST'])
def api_request_help():
    global help_request_id
    data = request.get_json()
    aisle = data.get('aisle', 'Unknown')
    
    help_request_id += 1
    req = {
        "id": help_request_id,
        "aisle": aisle,
        "time": datetime.now().strftime("%I:%M %p"),
        "status": "pending"
    }
    active_help_requests.insert(0, req) # Put newest at the top
    return jsonify({"status": "success"})

@app.route('/api/get_help')
def api_get_help():
    # Only return pending requests
    pending = [r for r in active_help_requests if r['status'] == 'pending']
    return jsonify(pending)

@app.route('/api/resolve_help/<int:req_id>', methods=['POST'])
def api_resolve_help(req_id):
    for r in active_help_requests:
        if r['id'] == req_id:
            r['status'] = 'resolved'
    return jsonify({"status": "success"})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)