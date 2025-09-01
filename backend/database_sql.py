import sqlite3

def create_database():
    conn = sqlite3.connect('research_publications.db')
    cursor = conn.cursor()

    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS affiliations (
        affiliation_id INTEGER PRIMARY KEY AUTOINCREMENT,
        institution_name TEXT NOT NULL,
        country TEXT NOT NULL
    )
    ''')

    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS authors (
        author_id INTEGER PRIMARY KEY AUTOINCREMENT,
        full_name TEXT NOT NULL,
        scopus_author_id TEXT UNIQUE,
        orcid TEXT UNIQUE
    )
    ''')

    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS author_affiliation (
        author_id INTEGER NOT NULL,
        affiliation_id INTEGER NOT NULL,
        is_primary BOOLEAN DEFAULT 0,
        PRIMARY KEY (author_id, affiliation_id),
        FOREIGN KEY (author_id) REFERENCES authors(author_id),
        FOREIGN KEY (affiliation_id) REFERENCES affiliations(affiliation_id)
    )
    ''')

    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS articles (
        article_id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        abstract TEXT,
        publication_name TEXT,
        doi TEXT UNIQUE,
        scopus_id TEXT UNIQUE,
        publication_date TEXT,
        source TEXT
    )
    ''')

    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS author_article (
        author_article_id INTEGER PRIMARY KEY AUTOINCREMENT,
        author_id INTEGER NOT NULL,
        article_id INTEGER NOT NULL,
        affiliation_id INTEGER,
        FOREIGN KEY (author_id) REFERENCES authors(author_id),
        FOREIGN KEY (article_id) REFERENCES articles(article_id),
        FOREIGN KEY (affiliation_id) REFERENCES affiliations(affiliation_id),
        UNIQUE (author_id, article_id, affiliation_id)
    )
    ''')

    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS articles_keywords (
        article_keyword_id INTEGER PRIMARY KEY AUTOINCREMENT,
        keyword TEXT NOT NULL,
        article_id INTEGER NOT NULL,
        FOREIGN KEY (article_id) REFERENCES articles(article_id)
    )
    ''')

    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS article_subject_areas (
        article_subject_area_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        level INTEGER,
        article_id INTEGER NOT NULL,
        FOREIGN KEY (article_id) REFERENCES articles(article_id)
    )
    ''')

  
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_author_name ON authors(full_name)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_affiliation_name ON affiliations(institution_name)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_article_title ON articles(title)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_author_article ON author_article(author_id, article_id)')

    conn.commit()
    conn.close()
    print(" Database schema created successfully with keywords and subject areas.")

if __name__ == '__main__':
    create_database()
