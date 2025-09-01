import os
import time
import subprocess
from typing import List, Dict, Any, Optional, Tuple
from flask import Flask, render_template, request, jsonify
import sqlite3
from sentence_transformers import SentenceTransformer
import chromadb
import sys 
import traceback 
from flask_cors import CORS 
import pandas as pd
import plotly.express as px

 

app = Flask(__name__)
CORS(app) 

CHROMA_DB_PATH = "./chroma_db"
COLLECTION_NAME = "research_papers"
EMBEDDING_MODEL = 'all-MiniLM-L6-v2'
BATCH_SIZE = 50
DATABASE_PATH = './research_publications.db'



def get_db_connection():
    
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row  
    return conn

def load_publications() -> List[Dict[str, Any]]:
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        
        cursor.execute("""
            SELECT 
                a.article_id, a.title, a.abstract, a.publication_name, 
                a.doi, a.scopus_id, a.publication_date, a.source
            FROM articles a
        """)
        articles = cursor.fetchall()
        
        publications = []
        for article in articles:
            
            cursor.execute("""
                SELECT 
                    au.author_id, au.full_name, au.scopus_author_id, au.orcid,
                    aa.affiliation_id,
                    aff.institution_name, aff.country
                FROM author_article aa
                JOIN authors au ON aa.author_id = au.author_id
                LEFT JOIN affiliations aff ON aa.affiliation_id = aff.affiliation_id
                WHERE aa.article_id = ?
            """, (article['article_id'],))
            
            authors_data = cursor.fetchall()
            
            # Organize authors and affiliations
            authors = []
            for author in authors_data:
                author_info = {
                    'name': author['full_name'],
                    'scopus_author_id': author['scopus_author_id'],
                    'orcid': author['orcid'],
                    'affiliations': []
                }
                
                if author['affiliation_id']:
                    author_info['affiliations'].append({
                        'institution_name': author['institution_name'],
                        'country': author['country']
                    })
                
                authors.append(author_info)
            
            
            cursor.execute("""
                SELECT keyword FROM articles_keywords
                WHERE article_id = ?
            """, (article['article_id'],))
            keywords = [row['keyword'] for row in cursor.fetchall()]
            
            
            cursor.execute("""
                SELECT name, level FROM article_subject_areas
                WHERE article_id = ?
            """, (article['article_id'],))
            subject_areas = [{'name': row['name'], 'level': row['level']} 
                           for row in cursor.fetchall()]
            
            
            publication = {
                'scopus_id': article['scopus_id'],
                'title': article['title'],
                'abstract': article['abstract'],
                'publication_name': article['publication_name'],
                'doi': article['doi'],
                'publication_date': article['publication_date'],
                'source': article['source'],
                'authors': authors,
                'keywords': keywords,
                'subject_areas': subject_areas
            }
            
            publications.append(publication)
        
        conn.close()
        print(f" Loaded {len(publications)} publications from database")
        return publications
        
    except Exception as e:
        print(f" Error loading publications from database: {e}")
        return []

publications = load_publications()

def get_author_affiliations(scopus_id: str, conn=None) -> Dict[str, Any]:
    
    should_close = False
    try:
        if not conn:
            conn = get_db_connection()
            should_close = True
        
        
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        
        cursor.execute("""
            SELECT article_id, title, publication_date, abstract, 
                   publication_name, doi, source
            FROM articles 
            WHERE scopus_id = ?
            LIMIT 1
        """, (scopus_id,))
        article = cursor.fetchone()
        
        if not article:
            return {}
            
       
        article_dict = dict(article)
        
        
        cursor.execute("""
            SELECT 
                au.author_id, 
                au.full_name, 
                au.scopus_author_id,
                aff.institution_name, 
                aff.country, 
                aaf.is_primary
            FROM author_article aa
            JOIN authors au ON aa.author_id = au.author_id
            LEFT JOIN author_affiliation aaf ON au.author_id = aaf.author_id
            LEFT JOIN affiliations aff ON aaf.affiliation_id = aff.affiliation_id
            WHERE aa.article_id = ?
            ORDER BY au.author_id, aaf.is_primary DESC
        """, (article_dict['article_id'],))
        
        authors = {}
        for row in cursor.fetchall():
            row_dict = dict(row)
            author_id = row_dict['author_id']
            if author_id not in authors:
                authors[author_id] = {
                    'name': row_dict['full_name'],
                    'scopus_author_id': row_dict['scopus_author_id'],
                    'primary_affiliation': None,
                    'other_affiliations': []
                }
            
            if row_dict['institution_name']:
                aff_info = f"{row_dict['institution_name']}, {row_dict['country']}" if row_dict['country'] else row_dict['institution_name']
                if row_dict['is_primary']:
                    authors[author_id]['primary_affiliation'] = aff_info
                else:
                    authors[author_id]['other_affiliations'].append(aff_info)
        
       
        authors_list = [
            {
                'name': author['name'],
                'scopus_author_id': author['scopus_author_id'],
                'primary_affiliation': author['primary_affiliation'] or 
                                      (author['other_affiliations'][0] if author['other_affiliations'] else "Unknown"),
                'other_affiliations': author['other_affiliations'][1:] if author['primary_affiliation'] and author['other_affiliations'] else author['other_affiliations']
            }
            for author in authors.values()
        ]
        
        return {
            'article_id': article_dict['article_id'],
            'title': article_dict['title'],
            'publication_date': article_dict['publication_date'],
            'abstract': article_dict['abstract'] if 'abstract' in article_dict else '',
            'publication_name': article_dict['publication_name'] if 'publication_name' in article_dict else '',
            'doi': article_dict['doi'] if 'doi' in article_dict else '',
            'source': article_dict['source'] if 'source' in article_dict else '',
            'authors': authors_list
        }
        
    except Exception as e:
        print(f" Error in get_author_affiliations: {e}")
        return {}
    finally:
        if should_close and conn:
            conn.close()


def install_dependencies():
    
    try:
        import onnxruntime
        print(" ONNX Runtime is already installed")
    except ImportError:
        print(" Installing ONNX Runtime...")
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "onnxruntime"])
            print(" ONNX Runtime installed successfully")
        except Exception as e:
            print(f" Failed to install ONNX Runtime: {e}")
            exit(1)

install_dependencies()

def initialize_embeddings_model():
    
    try:
        model = SentenceTransformer(EMBEDDING_MODEL)
        print(f" Loaded embedding model: {EMBEDDING_MODEL}")
        
        # Test the model
        test_embedding = model.encode("test")
        print(f" Embedding test successful (shape: {test_embedding.shape})")
        return model
    except Exception as e:
        print(f" Failed to load embedding model: {e}")
        exit(1)

model = initialize_embeddings_model()

def clear_chroma_directory():
    
    if not os.path.exists(CHROMA_DB_PATH):
        return True
    
    print(" Attempting to clear ChromaDB directory...")
    for attempt in range(5):
        try:
            
            time.sleep(1)
            
            
            for root, dirs, files in os.walk(CHROMA_DB_PATH):
                for file in files:
                    try:
                        os.unlink(os.path.join(root, file))
                    except Exception as e:
                        print(f" Could not delete {file}: {e}")
                for dir in dirs:
                    try:
                        import shutil
                        shutil.rmtree(os.path.join(root, dir))
                    except Exception as e:
                        print(f" Could not delete directory {dir}: {e}")
            
            
            try:
                import shutil
                shutil.rmtree(CHROMA_DB_PATH)
                print(" Successfully cleared ChromaDB directory")
                return True
            except Exception as e:
                print(f" Could not remove directory: {e}")
                
        except Exception as e:
            print(f" Clear attempt {attempt + 1} failed: {e}")
            time.sleep(2)
    
    print(" Failed to clear ChromaDB directory after multiple attempts")
    return False

def initialize_chroma() -> Tuple[chromadb.Client, chromadb.Collection]:
    """Initialize ChromaDB with comprehensive error handling"""
    clear_chroma_directory()
    
    try:
        
        client = chromadb.PersistentClient(path=CHROMA_DB_PATH)
        print(" ChromaDB client initialized successfully")
        
        
        collection = client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"}
        )
        print(f"📚 Collection '{COLLECTION_NAME}' ready")
        
        
        if publications and len(collection.get()['ids']) == 0:
            print("🔄 Populating collection with publications...")
            
            documents = []
            metadatas = []
            ids = []
            embeddings = []
            
            for pub in publications:
                if 'abstract' in pub and pub['abstract'] and isinstance(pub['abstract'], str):
                    documents.append(pub['abstract'])
                    metadatas.append({
                        'scopus_id': pub.get('scopus_id', ''),
                        'title': pub.get('title', ''),
                        'publication_name': pub.get('publication_name', ''),
                        'doi': pub.get('doi', ''),
                        'publication_date': pub.get('publication_date', ''),
                        'keywords': ', '.join(pub.get('keywords', []))
                    })
                    ids.append(str(pub.get('scopus_id', '')))
                    embeddings.append(model.encode(pub['abstract']).tolist())
            
            if documents:
                
                for i in range(0, len(documents), BATCH_SIZE):
                    collection.add(
                        documents=documents[i:i+BATCH_SIZE],
                        metadatas=metadatas[i:i+BATCH_SIZE],
                        ids=ids[i:i+BATCH_SIZE],
                        embeddings=embeddings[i:i+BATCH_SIZE]
                    )
                    print(f" Added batch {i//BATCH_SIZE + 1} ({len(documents[i:i+BATCH_SIZE])} docs)")
                
                print(f" Successfully added {len(documents)} documents")
            else:
                print(" No valid documents to add")
        
        return client, collection
        
    except Exception as e:
        print(f" ChromaDB initialization failed: {e}")
        print(" Falling back to in-memory client")
        client = chromadb.Client()
        collection = client.create_collection(COLLECTION_NAME)
        return client, collection

chroma_client, collection = initialize_chroma()



INTENTS = {
    "machine learning": {
        "patterns": [
            "machine learning", "deep learning", "neural networks",
            "artificial intelligence", "AI models", "ML algorithms",
            "computer vision", "natural language processing"
        ],
        "response": "Here are some publications about machine learning:",
        "category": "Computer Science"
    },
    "aquaculture": {
        "patterns": [
            "aquaculture", "fish farming", "aquatic species",
            "marine biology", "fisheries", "aquatic ecosystems",
            "seafood production", "marine conservation"
        ],
        "response": "Here are some publications about aquaculture:",
        "category": "Marine Biology"
    },
    "medical research": {
        "patterns": [
            "medical research", "clinical study", "healthcare",
            "patient outcomes", "medical diagnostics", "treatment",
            "disease prevention", "public health"
        ],
        "response": "Here are some medical research publications:",
        "category": "Medicine"
    }
}

def detect_intent(query: str) -> Tuple[Optional[str], str, str]:
    
    if not query or not isinstance(query, str):
        return None, "Here are the most relevant publications:", ""
    
    query_lower = query.lower()
    best_match = None
    highest_score = 0
    
    for intent, data in INTENTS.items():
        score = sum(1 for pattern in data['patterns'] if pattern.lower() in query_lower)
        if score > highest_score:
            highest_score = score
            best_match = (intent, data['response'], data.get('category', ''))
    
    return best_match if highest_score > 0 else (None, "Here are the most relevant publications:", "")

def search_publications(query: str, k: int = 5) -> List[Dict[str, Any]]:
    
    try:
        print(f"🔍 Starting search for: '{query}'")
        
        # Generate embedding
        query_embedding = model.encode(query).tolist()
        
        # Query ChromaDB
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=k,
            include=['metadatas', 'distances']
        )
        
        output = []
        conn = get_db_connection()
        
        conn.row_factory = sqlite3.Row
        
        for i, scopus_id in enumerate(results['ids'][0]):
            print(f"\n📄 Processing result {i+1} with Scopus ID: {scopus_id}")
            
            
            article_data = get_author_affiliations(scopus_id, conn)
            
            if not article_data:
                print(f"⚠️ No article data found for Scopus ID: {scopus_id}")
                continue
                
            
            cursor = conn.cursor()
            cursor.execute("""
                SELECT keyword FROM articles_keywords 
                WHERE article_id = ?
            """, (article_data['article_id'],))
            keywords = [{'keyword': row['keyword']} for row in cursor.fetchall()]
            
            
            cursor.execute("""
                SELECT name, level FROM article_subject_areas 
                WHERE article_id = ?
            """, (article_data['article_id'],))
            subject_areas = [dict(row) for row in cursor.fetchall()]
            
            
            publication = {
                **article_data,
                'scopus_id': scopus_id,
                'subject_areas': subject_areas,
                'keywords': keywords,
                'similarity_score': round(1 - results['distances'][0][i], 4),
                'citation_count': 0  
            }
            
            output.append(publication)
        
        conn.close()
        
        if not output:
            print(f"❌ No results after processing. Debug info:")
            print(f"- ChromaDB results count: {len(results['ids'][0])}")
            print(f"- First ChromaDB result: {results['metadatas'][0][0] if results['metadatas'][0] else 'None'}")
            print(f"- Sample document: {collection.get()['documents'][0][:100] if collection.get()['documents'] else 'None'}")
        
        return sorted(output, key=lambda x: x['similarity_score'], reverse=True)
    
    except Exception as e:
        print(f" Critical search error: {str(e)}")
        traceback.print_exc()
        if 'conn' in locals():
            conn.close()
        return []



@app.route('/')
def home():
    return render_template('index.html')

@app.route('/search', methods=['POST'])
def handle_search():
    query = request.form.get('query', '').strip()
    publication_date = request.form.get('publication_date', '').strip()
    author_name = request.form.get('author_name', '').strip()

    if not query:
        return jsonify({
            'success': False,
            'error': 'Empty query',
            'message': 'Please enter a search term'
        }), 400

    try:
        intent, intent_response, category = detect_intent(query)

        all_results = search_publications(query)

       
        filtered_results = []
        for result in all_results:
            try:
                
                if publication_date and result.get("publication_date") != publication_date:
                    continue

                
                if author_name:
                    authors = result.get("authors", [])
                    matched_author = any(
                        author_name.lower() in (a.get("name") or '').lower()
                        for a in authors
                    )
                    if not matched_author:
                        continue

                filtered_results.append(result)

            except Exception as filter_err:
                print(" Error while filtering a result:", filter_err)
                print("Result object:", result)
                continue

        return jsonify({
            'success': True,
            'query': query,
            'intent': intent,
            'category': category,
            'intent_response': intent_response,
            'count': len(filtered_results),
            'results': filtered_results
        })

    except Exception as e:
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': str(e),
            'message': 'An error occurred during search'
        }), 500

@app.route('/visualization', methods=['GET'])
def author_count_by_article():
    conn = None
    try:
        conn = get_db_connection()
        
        query = '''
        SELECT 
            CASE 
                WHEN LENGTH(ar.title) > 50 THEN SUBSTRING(ar.title, 1, 50) || '...'
                ELSE ar.title
            END as short_title,
            ar.title as full_title,
            ar.publication_date, 
            COUNT(DISTINCT aa.author_id) AS author_count
        FROM articles ar
        JOIN author_article aa ON ar.article_id = aa.article_id
        GROUP BY ar.article_id
        ORDER BY ar.publication_date
        '''

        df = pd.read_sql_query(query, conn)

        if df.empty:
            return jsonify({'error': 'No data found'}), 404

        fig = px.bar(
            df,
            x='short_title',
            y='author_count',
            color='publication_date',
            hover_data=['full_title'],  
            title='Nombre d\'auteurs par article et date de publication',
            labels={
                'short_title': 'Titre de l\'article',
                'author_count': 'Nombre d\'auteurs',
                'publication_date': 'Date'
            }
        )

        fig.update_layout(
            xaxis_tickangle=-45,
            height=600,
            autosize=True,
            margin=dict(l=50, r=50, b=150, t=50, pad=10),
            hovermode='closest'
        )

        
        fig.update_traces(
            hovertemplate=(
                "<b>%{customdata[0]}</b><br>" +
                "Auteurs: %{y}<br>" +
                "Date: %{marker.color}<extra></extra>"
            )
        )

        return jsonify(fig.to_json())

    except Exception as e:
        print(f"❌ Error loading visualization: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()


if __name__ == '__main__':
    
    print("\n🔍 Startup Verification:")
    print(f"- Publications loaded: {len(publications)}")
    print(f"- Documents in collection: {len(collection.get()['ids'])}")
    
    
    if len(publications) > 0:
        test_query = "machine learning"
        test_results = search_publications(test_query, 1)
        print(f"- Test search for '{test_query}': {len(test_results)} results")
        if test_results:
            print(f"  Top result: {test_results[0]['title'][:50]}...")
    
   
    app.run(debug=True, host='0.0.0.0', port=5000)