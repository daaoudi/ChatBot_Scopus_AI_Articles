import json
import sqlite3
from typing import Dict, List, Union, Optional

# Constants
JSON_FILE_PATH = './enhanced_publication_data_5.json'  
DATABASE_PATH = './research_publications.db'  

def process_affiliations(cursor: sqlite3.Cursor, data: Dict) -> Dict[str, int]:
    """Process and insert affiliations into the database."""
    affiliation_map = {}
    if 'affiliations' in data and isinstance(data['affiliations'], list):
        for aff in data['affiliations']:
            try:
                institution = aff.get('institution')
                country = aff.get('country')
                
                if not institution:
                    continue
                    
                cursor.execute(
                    "INSERT OR IGNORE INTO affiliations (institution_name, country) VALUES (?, ?)",
                    (institution, country)
                )
                
                
                cursor.execute(
                    "SELECT affiliation_id FROM affiliations WHERE institution_name = ?",
                    (institution,)
                )
                result = cursor.fetchone()
                affiliation_map[institution] = result[0] if result else None
                
            except Exception as e:
                print(f" Failed to process affiliation: {str(e)}")
                continue
    return affiliation_map

def process_authors(cursor: sqlite3.Cursor, data: Dict, affiliation_map: Dict[str, int]) -> Dict[str, int]:
    """Process and insert authors and their affiliations."""
    author_map = {}
    if 'authors' in data and isinstance(data['authors'], list):
        for author in data['authors']:
            try:
                author_name = author.get('name', '').strip()
                if not author_name:
                    continue
                
                
                cursor.execute(
                    "INSERT OR IGNORE INTO authors (full_name) VALUES (?)",
                    (author_name,)
                )
                
                cursor.execute(
                    "SELECT author_id FROM authors WHERE full_name = ?",
                    (author_name,)
                )
                author_id = cursor.fetchone()[0]
                author_map[author_name] = author_id
                
                
                primary_aff = author.get('affiliation_principale')
                if primary_aff and primary_aff in affiliation_map:
                    try:
                        cursor.execute(
                            """INSERT OR IGNORE INTO author_affiliation 
                               (author_id, affiliation_id, is_primary) 
                               VALUES (?, ?, 1)""",
                            (author_id, affiliation_map[primary_aff])
                        )
                    except Exception as e:
                        print(f" Failed to add primary affiliation for {author_name}: {str(e)}")
                
                
                if 'affiliation_multiples' in author and isinstance(author['affiliation_multiples'], list):
                    for aff_set in author['affiliation_multiples']:
                        for inst in aff_set.values():
                            if inst in affiliation_map and inst != primary_aff:
                                try:
                                    cursor.execute(
                                        """INSERT OR IGNORE INTO author_affiliation 
                                           (author_id, affiliation_id, is_primary) 
                                           VALUES (?, ?, 0)""",
                                        (author_id, affiliation_map[inst])
                                    )
                                except Exception as e:
                                    print(f" Failed to add secondary affiliation for {author_name}: {str(e)}")
                                    
            except Exception as e:
                print(f" Failed to process author {author.get('name', 'Unknown')}: {str(e)}")
                continue
    return author_map

def insert_article(cursor: sqlite3.Cursor, data: Dict) -> Optional[int]:
    """Insert article into the database."""
    try:
        cursor.execute(
            """INSERT INTO articles (
                title, abstract, publication_name, doi, scopus_id, 
                publication_date, source
            ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                data.get('title'),
                data.get('abstract'),
                data.get('publication_name'),
                data.get('doi'),
                data.get('scopus_id'),
                data.get('publication_date'),
                data.get('source')
            )
        )
        return cursor.lastrowid
    except sqlite3.IntegrityError as e:
        print(f" Article already exists or has duplicate DOI: {data.get('doi')}")
        return None
    except Exception as e:
        print(f" Failed to insert article: {str(e)}")
        return None

def link_authors_to_article(
    cursor: sqlite3.Cursor, 
    data: Dict, 
    author_map: Dict[str, int], 
    affiliation_map: Dict[str, int], 
    article_id: int
) -> None:
    
    if 'authors' not in data or not isinstance(data['authors'], list):
        return
        
    for author in data['authors']:
        author_name = author.get('name', '').strip()
        if not author_name or author_name not in author_map:
            continue
            
        try:
            
            primary_aff = author.get('affiliation_principale')
            aff_id = affiliation_map.get(primary_aff) if primary_aff else None
            
            cursor.execute(
                """INSERT OR IGNORE INTO author_article 
                   (author_id, article_id, affiliation_id) 
                   VALUES (?, ?, ?)""",
                (author_map[author_name], article_id, aff_id)
            )
        except Exception as e:
            print(f" Failed to link author {author_name} to article: {str(e)}")

def insert_keywords(cursor: sqlite3.Cursor, data: Dict, article_id: int) -> None:
    
    if 'keywords' in data and isinstance(data['keywords'], list):
        for keyword in data['keywords']:
            if not keyword:
                continue
                
            try:
                cursor.execute(
                    "INSERT OR IGNORE INTO articles_keywords (keyword, article_id) VALUES (?, ?)",
                    (str(keyword).strip(), article_id)
                )
            except Exception as e:
                print(f" Failed to insert keyword {keyword}: {str(e)}")

def insert_subject_areas(cursor: sqlite3.Cursor, data: Dict, article_id: int) -> None:
    
    if 'subject_areas' in data and isinstance(data['subject_areas'], list):
        for subject in data['subject_areas']:
            if not subject.get('name'):
                continue
                
            try:
                cursor.execute(
                    """INSERT OR IGNORE INTO article_subject_areas 
                       (name, level, article_id) VALUES (?, ?, ?)""",
                    (subject['name'], subject.get('level'), article_id)
                )
            except Exception as e:
                print(f" Failed to insert subject area {subject.get('name')}: {str(e)}")

def insert_data_from_json(json_file_path: str = JSON_FILE_PATH) -> None:
    
    print(f" Loading data from: {json_file_path}")
    
    
    try:
        with open(json_file_path, 'r', encoding='utf-8') as file:
            content = json.load(file)
        print(" JSON file loaded successfully")
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON format: {str(e)}")
    except FileNotFoundError:
        raise ValueError(f"File not found: {json_file_path}")
    except Exception as e:
        raise ValueError(f"Failed to read JSON file: {str(e)}")
    
    
    publications = content if isinstance(content, list) else [content]
    
    if not publications:
        print(" No publications found in the JSON file")
        return
    
    print(f" Found {len(publications)} publication(s) to process")
    
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        conn.execute("PRAGMA foreign_keys = ON")  
        print(f" Connected to database at: {DATABASE_PATH}")
        
        success_count = 0
        failure_count = 0
        
        for pub_idx, data in enumerate(publications, 1):
            pub_title = data.get('title', f"Publication #{pub_idx}")
            print(f"\n Processing {pub_idx}/{len(publications)}: {pub_title[:50]}...")
            
            try:
                cursor = conn.cursor()
                
                
                if not all(key in data for key in ['title', 'doi']):
                    print(" Skipping - missing required fields (title or doi)")
                    failure_count += 1
                    continue
                
                
                affiliation_map = process_affiliations(cursor, data)
                print(f"  Processed {len(affiliation_map)} affiliations")
                
                author_map = process_authors(cursor, data, affiliation_map)
                print(f" Processed {len(author_map)} authors")
                
                article_id = insert_article(cursor, data)
                if not article_id:
                    failure_count += 1
                    continue
                
                link_authors_to_article(cursor, data, author_map, affiliation_map, article_id)
                
                insert_keywords(cursor, data, article_id)
                if 'keywords' in data:
                    print(f" Added {len(data['keywords'])} keywords")
                
                insert_subject_areas(cursor, data, article_id)
                if 'subject_areas' in data:
                    print(f" Added {len(data['subject_areas'])} subject areas")
                
                conn.commit()
                success_count += 1
                print(f" Successfully inserted publication")
                
            except sqlite3.Error as db_error:
                conn.rollback()
                print(f" Database error: {str(db_error)}")
                failure_count += 1
            except Exception as pub_error:
                conn.rollback()
                print(f" Unexpected error: {str(pub_error)}")
                failure_count += 1
        
        print(f"\n Final results:")
        print(f" {success_count} succeeded")
        print(f" {failure_count} failed")
        
    except sqlite3.Error as e:
        raise ValueError(f"Database connection error: {str(e)}")
    finally:
        if 'conn' in locals():
            conn.close()
            print(" Database connection closed")

if __name__ == '__main__':
    try:
        insert_data_from_json()  
    except ValueError as e:
        print(f" Error: {str(e)}")
        exit(1)
    except KeyboardInterrupt:
        print("\n Operation cancelled by user")
        exit(0)