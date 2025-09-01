import requests
import json
import time
from pprint import pprint
from dotenv import load_dotenv
import os
from urllib.parse import quote

load_dotenv()


SCOPUS_API_KEY = os.getenv("SCOPUS_API_KEY")
SCOPUS_HEADERS = {
    "Accept": "application/json",
    "X-ELS-APIKey": SCOPUS_API_KEY
}

CROSSREF_HEADERS = {
    "Accept": "application/json",
    "User-Agent": "AcademicResearch/1.4 (mailto:test4.email@example.com)"
}

OPENALEX_API_URL = "https://api.openalex.org"
SCOPUS_SEARCH_URL = "https://api.elsevier.com/content/search/scopus"
SCOPUS_ABSTRACT_URL = "https://api.elsevier.com/content/abstract/scopus_id/"

SEARCH_QUERY = "machine learning"
MAX_RESULTS = 20
OUTPUT_FILE = "enhanced_publication_data_5.json"

def search_scopus():
    
    params = {
        "query": SEARCH_QUERY,
        "count": MAX_RESULTS,
    }
    
    try:
        response = requests.get(SCOPUS_SEARCH_URL, headers=SCOPUS_HEADERS, params=params)
        response.raise_for_status()
        results = response.json().get("search-results", {}).get("entry", [])
        
        return [{
            "scopus_id": entry.get("dc:identifier", "").replace("SCOPUS_ID:", ""),
            "doi": entry.get("prism:doi"),
            "title": entry.get("dc:title")
        } for entry in results]
    except Exception as e:
        print(f"Scopus search error: {str(e)}")
        return []

def search_crossref():
    """Search Crossref API"""
    params = {
        "query": SEARCH_QUERY,
        "rows": MAX_RESULTS,
        "select": "DOI,title"
    }
    
    try:
        response = requests.get("https://api.crossref.org/works", headers=CROSSREF_HEADERS, params=params)
        response.raise_for_status()
        return [{
            "doi": item.get("DOI"),
            "title": item.get("title", [""])[0]
        } for item in response.json().get("message", {}).get("items", [])]
    except Exception as e:
        print(f"Crossref search error: {str(e)}")
        return []

def fetch_scopus_data(scopus_id):
    """Fetch data from Scopus API"""
    try:
        response = requests.get(
            f"{SCOPUS_ABSTRACT_URL}{scopus_id}",
            headers=SCOPUS_HEADERS,
        )
        response.raise_for_status()
        data = response.json()
        
        return {
            "source": "Scopus",
            "scopus_id": scopus_id,
            "title": data.get("abstracts-retrieval-response", {}).get("coredata", {}).get("dc:title"),
            "publication_name": data.get("abstracts-retrieval-response", {}).get("coredata", {}).get("prism:publicationName"),
            "doi": data.get("abstracts-retrieval-response", {}).get("coredata", {}).get("prism:doi"),
            "publication_date": data.get("abstracts-retrieval-response", {}).get("coredata", {}).get("prism:coverDate"),
            "citation_count": int(data.get("abstracts-retrieval-response", {}).get("coredata", {}).get("citedby-count", 0)),
            "abstract": data.get("abstracts-retrieval-response", {}).get("coredata", {}).get("dc:description"),
            "keywords": extract_scopus_keywords(data),
            "subject_areas": extract_scopus_subject_areas(data),
            "authors": extract_scopus_authors(data),
            "affiliations": extract_scopus_affiliations(data)
        }
    except Exception as e:
        print(f"  -> Scopus Error: {str(e)}")
        return None

def fetch_crossref_data(doi):
    """Fetch data from Crossref API"""
    try:
        response = requests.get(f"https://api.crossref.org/works/{doi}", headers=CROSSREF_HEADERS)
        response.raise_for_status()
        data = response.json().get("message", {})
        
        return {
            "source": "Crossref",
            "title": data.get("title", [""])[0],
            "publication_name": data.get("container-title", [""])[0],
            "doi": doi,
            "publication_date": get_publication_date(data),
            "citation_count": data.get("is-referenced-by-count", 0),
            "abstract": clean_abstract(data.get("abstract")),
            "keywords": data.get("subject", []),
            "authors": extract_crossref_authors(data),
            "affiliations": extract_crossref_affiliations(data)
        }
    except Exception as e:
        print(f"  -> Crossref Error: {str(e)}")
        return None

def fetch_openalex_data(doi):
    """Fetch data from OpenAlex API"""
    try:
        encoded_doi = quote(doi, safe='')
        response = requests.get(f"{OPENALEX_API_URL}/works/doi:{encoded_doi}")
        response.raise_for_status()
        data = response.json()
        
        return {
            "source": "OpenAlex",
            "citation_count": data.get("cited_by_count", 0),
            "subject_areas": extract_openalex_concepts(data),
            "keywords": extract_openalex_keywords(data),
            "authors": extract_openalex_authors(data),
            "affiliations": extract_openalex_institutions(data)
        }
    except Exception as e:
        print(f"  -> OpenAlex Error: {str(e)}")
        return None

def extract_scopus_authors(data):
    
    authors = []
    author_list = data.get("abstracts-retrieval-response", {}).get("authors", {}).get("author", [])
    affiliation_list = data.get("abstracts-retrieval-response", {}).get("affiliation", [])
    
    if isinstance(affiliation_list, dict):
        affiliation_list = [affiliation_list]
    
    aff_map = {aff.get("@id"): aff for aff in affiliation_list if isinstance(aff, dict)}
    
    for author in author_list:
        author_data = {
            "name": author.get("ce:indexed-name"),
            "scopus_id": author.get("@auid"),
            "orcid": author.get("ce:orcid", "").split("/")[-1] if author.get("ce:orcid") else None,
            "affiliations": []
        }
        
        for aff_id in author.get("@afid", "").split():
            if aff_id in aff_map:
                author_data["affiliations"].append({
                    "institution": aff_map[aff_id].get("affilname"),
                    "country": aff_map[aff_id].get("affiliation-country"),
                    "scopus_affiliation_id": aff_id
                })
        
        authors.append(author_data)
    
    return authors

def extract_scopus_affiliations(data):
    
    affiliations = []
    affiliation_list = data.get("abstracts-retrieval-response", {}).get("affiliation", [])
    
    if isinstance(affiliation_list, dict):
        affiliation_list = [affiliation_list]
    
    for aff in affiliation_list:
        if isinstance(aff, dict):
            affiliations.append({
                "institution": aff.get("affilname"),
                "country": aff.get("affiliation-country"),
                "scopus_affiliation_id": aff.get("@id")
            })
    
    return affiliations

def extract_scopus_keywords(data):
    
    keywords = data.get("abstracts-retrieval-response", {}).get("coredata", {}).get("authkeywords")
    if isinstance(keywords, str):
        return [kw.strip() for kw in keywords.split("|") if kw.strip()]
    elif isinstance(keywords, list):
        return [kw.get("$", "").strip() for kw in keywords if kw.get("$", "").strip()]
    return []

def extract_scopus_subject_areas(data):
    
    return [{"code": area.get("@abbrev"), "name": area.get("$")} 
            for area in data.get("abstracts-retrieval-response", {}).get("coredata", {}).get("subject-area", [])]

def extract_crossref_authors(data):
    
    authors = []
    for author in data.get("author", []):
        author_data = {
            "name": f"{author.get('given', '')} {author.get('family', '')}".strip(),
            "orcid": author.get("ORCID", "").split("/")[-1] if author.get("ORCID") else None,
            "affiliations": []
        }
        
        if author.get("affiliation"):
            for aff in author.get("affiliation", []):
                author_data["affiliations"].append({
                    "institution": aff.get("name"),
                    "country": aff.get("country")
                })
        
        authors.append(author_data)
    
    return authors

def extract_crossref_affiliations(data):
    
    affiliations = set()
    for author in data.get("author", []):
        if author.get("affiliation"):
            for aff in author.get("affiliation", []):
                if aff.get("name"):
                    affiliations.add((aff.get("name"), aff.get("country")))
    
    return [{"institution": name, "country": country} for name, country in affiliations]

def extract_openalex_authors(data):
    
    authors = []
    for author in data.get("authorships", []):
        author_data = {
            "name": author.get("author", {}).get("display_name", ""),
            "orcid": author.get("author", {}).get("orcid", "").split("/")[-1] if author.get("author", {}).get("orcid") else None,
            "affiliations": []
        }
        
        for institution in author.get("institutions", []):
            author_data["affiliations"].append({
                "institution": institution.get("display_name"),
                "country": institution.get("country_code")
            })
        
        authors.append(author_data)
    
    return authors

def extract_openalex_institutions(data):
    
    institutions = set()
    for author in data.get("authorships", []):
        for institution in author.get("institutions", []):
            if institution.get("display_name"):
                institutions.add((institution.get("display_name"), institution.get("country_code")))
    
    return [{"institution": name, "country": country} for name, country in institutions]

def extract_openalex_concepts(data):
    
    return [{"name": concept.get("display_name"), "level": concept.get("level")} 
            for concept in data.get("concepts", []) 
            if concept.get("score", 0) > 0.5]

def extract_openalex_keywords(data):
    
    keywords = set()
    if data.get("abstract_inverted_index"):
        keywords.update(data["abstract_inverted_index"].keys())
    if data.get("keywords"):
        for kw in data["keywords"]:
            if kw.get("keyword"):
                keywords.add(kw["keyword"])
    return list(keywords)

def get_publication_date(data):
    
    date_parts = data.get("issued", {}).get("date-parts", [[]])[0]
    if len(date_parts) >= 3:
        return f"{date_parts[0]}-{date_parts[1]:02d}-{date_parts[2]:02d}"
    elif len(date_parts) >= 2:
        return f"{date_parts[0]}-{date_parts[1]:02d}-01"
    elif len(date_parts) >= 1:
        return f"{date_parts[0]}-01-01"
    return None

def clean_abstract(abstract):
    
    if not abstract:
        return None
    if isinstance(abstract, str):
        return abstract.replace("<jats:p>", "").replace("</jats:p>", "")
    return abstract

def get_article_details(scopus_id=None, doi=None):
    
    
    article = None
    
    
    if scopus_id:
        print(f"Fetching data for Scopus ID: {scopus_id}")
        article = fetch_scopus_data(scopus_id)
    
    
    if article is None and doi:
        print(f"Fetching data for DOI from Crossref: {doi}")
        article = fetch_crossref_data(doi)
    
    
    if doi:
        openalex_data = fetch_openalex_data(doi)
        if openalex_data:
            if article:
                
                article["citation_count"] = openalex_data.get("citation_count", article["citation_count"])
                article["subject_areas"].extend(openalex_data.get("subject_areas", []))
            else:
                article = openalex_data
    
    if article is None:
        print("No valid identifiers provided.")
    
    return article

def main():
    print(f" Searching for: '{SEARCH_QUERY}'")

    
    search_results = search_scopus()

    
    if not search_results:
        print("No results from Scopus. Trying Crossref...")
        search_results = search_crossref()

    if not search_results:
        print("No results found. Exiting.")
        return

    articles = []
    for i, result in enumerate(search_results, 1):
        title = result.get('title', 'Untitled')[:70]
        scopus_id = result.get("scopus_id")
        doi = result.get("doi")

        print(f"\n({i}/{len(search_results)}) Processing: {title}...")
        print(f"  DOI: {doi or 'None'} | Scopus ID: {scopus_id or 'None'}")

        article = get_article_details(scopus_id=scopus_id, doi=doi)

        if article:
            articles.append(article)
            print(f"   Success ({article['source']})")

            
            if article.get("authors"):
                print(f"  Authors: {len(article['authors'])} with affiliations")
            else:
                print("  No author information found")
        else:
            print("   Failed to retrieve details")

        time.sleep(1)  

    if articles:
        print(f"\n Saving {len(articles)} articles to {OUTPUT_FILE}")
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            json.dump(articles, f, ensure_ascii=False, indent=4)

        print("\nSample article structure:")
        sample = next((a for a in articles if a.get("authors")), articles[0] if articles else None)
        if sample:
            pprint({
                "title": sample["title"],
                "source": sample["source"],
                "scopus_id": sample.get("scopus_id"),
                "doi": sample.get("doi"),
                "citation_count": sample["citation_count"],
                "authors": [
                    {
                        "name": a["name"],
                        "scopus_id": a.get("scopus_id"),
                        "orcid": a.get("orcid"),
                        "affiliations": [
                            {k: v for k, v in aff.items() if v} 
                            for aff in a.get("affiliations", [])
                        ]
                    } for a in sample["authors"][:2]
                ] if sample.get("authors") else [],
                "subject_areas": sample.get("subject_areas", [])[:3],
                "keywords": sample.get("keywords", [])[:5]
            }, width=120)
    else:
        print("\n No articles were successfully fetched.")

if __name__ == "__main__":
    main()