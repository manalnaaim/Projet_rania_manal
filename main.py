"""Outils CLI facultatifs."""
import argparse
import sqlite3
from pathlib import Path
from agent import DBAgent

def create_demo_db(path="demo.db", force=False):
    p = Path(path)
    if p.exists() and not force:
        return
    conn = sqlite3.connect(p)
    conn.executescript("""
    DROP TABLE IF EXISTS commandes; DROP TABLE IF EXISTS clients;
    CREATE TABLE clients(id INTEGER PRIMARY KEY, nom TEXT, email TEXT, ville TEXT);
    CREATE TABLE commandes(id INTEGER PRIMARY KEY, client_id INTEGER, montant REAL, statut TEXT,
      FOREIGN KEY(client_id) REFERENCES clients(id));
    INSERT INTO clients VALUES
      (1,'Amine','amine@example.com','Casablanca'),
      (2,'Sara','sara@example.com','Rabat'),
      (3,'Youssef','youssef@example.com','Casablanca');
    INSERT INTO commandes VALUES
      (1,1,250,'payee'),(2,1,120,'payee'),(3,2,80,'annulee'),
      (4,3,450,'payee'),(5,3,90,'en_attente');
    """)
    conn.commit()
    conn.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()
    create_demo_db(force=args.reset)
    print("Base de démonstration prête. Lancez l'interface avec : uvicorn api:app --reload")
