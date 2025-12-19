#!/usr/bin/env python3
"""
NexusOne MCP Hackathon - Professional Streaming Client
A highly visual, interactive tester for the MCP HTTP Streamable Server.
"""
import requests
import json
import time
import sys
import os

# --- Configuration ---
URL = "http://localhost:8765/mcp/stream"
KEY = "1234"

# --- UI Colors ---
GREEN = '\033[92m'
BLUE = '\033[94m'
YELLOW = '\033[93m'
RED = '\033[91m'
BOLD = '\033[1m'
CYAN = '\033[96m'
NC = '\033[0m' # No Color

# Session Memory (to make demo easier)
last_file_path = ""
last_job_id = ""
default_owner = "asrivastava@nexuscognitive.com"

def print_header(title):
    print(f"\n{BOLD}{CYAN}{'='*60}{NC}")
    print(f"{BOLD}{CYAN} {title.center(58)} {NC}")
    print(f"{BOLD}{CYAN}{'='*60}{NC}")

def print_status(status, message):
    color = YELLOW
    icon = "⏳"
    
    s_upper = status.upper()
    if s_upper in ['COMPLETE', 'UPLOADED', 'TRIGGERED', 'SUCCESS']:
        color = GREEN
        icon = "✅"
    elif s_upper in ['ERROR', 'FAILED']:
        color = RED
        icon = "❌"
    elif s_upper in ['SUBMITTING', 'CHECKING']:
        color = BLUE
        icon = "📤"

    print(f" {color}{BOLD}[{s_upper:10}]{NC} {icon} {message}")

def stream_call(method, params):
    global last_file_path, last_job_id
    
    print_header(f"STREAMING: {method}")
    print(f"{BOLD}Parameters:{NC} {json.dumps(params, indent=2)}\n")
    
    headers = {'Authorization-PSK': KEY, 'Content-Type': 'application/json'}
    payload = {"jsonrpc": "2.0", "method": method, "params": params, "id": int(time.time())}
    
    try:
        r = requests.post(URL, headers=headers, json=payload, stream=True, timeout=300)
        r.raise_for_status()
        
        for line in r.iter_lines():
            if line:
                chunk = json.loads(line.decode('utf-8'))
                
                if "error" in chunk:
                    print_status("ERROR", chunk['error'].get('message'))
                    continue
                
                res = chunk.get('result', {})
                status = res.get('status', 'update')
                msg = res.get('message', 'Processing...')
                
                print_status(status, msg)
                
                # Update Session Memory
                if 'file_path' in res: last_file_path = res['file_path']
                if 'job_id' in res: last_job_id = res['job_id']
                
                # Show Final Block
                if status.lower() in ['complete', 'uploaded', 'triggered', 'timeout']:
                    print(f"\n{BOLD}{GREEN}--- FINAL RESULT SUMMARY ---{NC}")
                    important = ['file_id', 'file_path', 'job_id', 'flow_url', 'final_status']
                    for field in important:
                        if field in res:
                            print(f"{BOLD}{field:12}:{NC} {res[field]}")
                    
                    if 'details' in res:
                        print(f"\n{BOLD}Technical Details (JSON):{NC}")
                        print(json.dumps(res['details'], indent=2))

    except KeyboardInterrupt:
        print(f"\n{RED}Stopping stream...{NC}")
    except Exception as e:
        print(f"\n{RED}{BOLD}FATAL ERROR: {str(e)}{NC}")
    
    print(f"\n{CYAN}{'='*60}{NC}\n")
    input(f"{BOLD}Press Enter to return to menu...{NC}")

def get_input(prompt, default=""):
    display = f"{BOLD}{prompt}{NC}"
    if default:
        display += f" [{YELLOW}{default}{NC}]"
    display += ": "
    val = input(display)
    return val if val else default

if __name__ == "__main__":
    while True:
        os.system('clear' if os.name == 'posix' else 'cls')
        print_header("NEXUSONE MCP SERVER - PRO TESTER")
        
        print(f" {BOLD}1.{NC} upload_file          {BLUE}(Local CSV -> S3){NC}")
        print(f" {BOLD}2.{NC} ingest_from_file    {BLUE}(S3 -> DB Table){NC}")
        print(f" {BOLD}3.{NC} ingest_from_database{BLUE}(JDBC -> DB Table){NC}")
        print(f" {BOLD}4.{NC} check_job_status    {BLUE}(Live Monitoring){NC}")
        print(f" {BOLD}5.{NC} trigger_job         {BLUE}(Run Job Again){NC}")
        print(f" {BOLD}q.{NC} Exit")
        
        print(f"\n{BOLD}SESSION MEMORY:{NC}")
        print(f"  Last S3 Path: {YELLOW}{last_file_path if last_file_path else 'None'}{NC}")
        print(f"  Last Job ID : {YELLOW}{last_job_id if last_job_id else 'None'}{NC}")

        c = input(f"\n{BOLD}Select Option: {NC}").lower()
        if c == 'q': break
        
        if c == "1":
            path = get_input("Local File Path", "/Users/ashitasrivastava/Documents/MCP_Server/test_upload.csv")
            stream_call("upload_file", {"file_path": path})
            
        elif c == "2":
            path = get_input("S3 Path", last_file_path)
            schema = get_input("Target Schema", "demo_schema")
            table = get_input("Target Table", "leads_data")
            name = get_input("Job Name", f"ingest_leads_{int(time.time()) % 1000}")
            owner = get_input("Owner ID", default_owner)
            stream_call("ingest_from_file", {
                "name": name,
                "file_path": path, 
                "schema_name": schema, 
                "table": table, 
                "mode": "append", 
                "file_format": "csv",
                "owner_id": owner
            })
            
        elif c == "3":
            name = get_input("Job Name", f"db_ingest_{int(time.time()) % 1000}")
            owner = get_input("Owner ID", default_owner)
            stream_call("ingest_from_database", {
                "name": name,
                "jdbc_url": "jdbc:postgresql://host:5432/db", "jdbc_username": "user", "jdbc_password": "pass",
                "jdbc_type": "query", "jdbc_query": "SELECT * FROM users LIMIT 5",
                "schema_name": "demo_schema", "table": "db_leads", "mode": "append",
                "owner_id": owner
            })
            
        elif c == "4":
            jid = get_input("Job ID to monitor", last_job_id)
            stream_call("check_job_status", {"job_id": jid})
            
        elif c == "5":
            jid = get_input("Job ID to trigger", last_job_id)
            stream_call("trigger_job", {"job_id": jid})
        else:
            print(f"{RED}Invalid selection.{NC}")
            time.sleep(1)
