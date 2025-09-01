import pandas as pd
import json
import re
from unidecode import unidecode
from collections import defaultdict

def clean_text(text):
    
    if pd.isna(text):
        return text
    
    text = str(text)
    
    text = unidecode(text)
    
    text = ' '.join(text.split())
    return text.strip()

def normalize_affiliations(affiliations):
    
    normalized = []
    for aff in affiliations:
        
        institution = clean_text(aff.get('institution', ''))
        country = clean_text(aff.get('country', ''))
        
        
        country_mapping = {
            'United States of America': 'United States',
            'USA': 'United States',
            'UK': 'United Kingdom',
            'The Netherlands': 'Netherlands'
        }
        country = country_mapping.get(country, country)
        
        if institution:
            normalized.append({
                'institution': institution,
                'country': country if country else None,
                'scopus_affiliation_id': aff.get('scopus_affiliation_id')
            })
    return normalized

def normalize_authors(authors, affiliation_map):
    
    normalized = []
    seen_authors = set()
    
    for author in authors:
        
        name = clean_text(author.get('name', ''))
        if not name or name in seen_authors:
            continue
            
        seen_authors.add(name)
        
       
        principal_aff = clean_text(author.get('affiliation_principale', ''))
        
        
        principal_aff_id = None
        multiple_aff_ids = []
        
        if principal_aff in affiliation_map:
            principal_aff_id = affiliation_map[principal_aff]
        
        
        if 'affiliation_multiples' in author:
            for aff_set in author['affiliation_multiples']:
                for inst_key, institution in aff_set.items():
                    cleaned_inst = clean_text(institution)
                    if cleaned_inst in affiliation_map and cleaned_inst != principal_aff:
                        multiple_aff_ids.append(affiliation_map[cleaned_inst])
        
        
        multiple_aff_ids = list(set(multiple_aff_ids))
        
        normalized.append({
            'name': name,
            'principal_affiliation': principal_aff,
            'principal_affiliation_id': principal_aff_id,
            'other_affiliation_ids': multiple_aff_ids
        })
    
    return normalized

def process_json_data(json_file):
    
    with open(json_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    
    df = pd.DataFrame(data)
    
    
    text_columns = ['title', 'abstract', 'publication_name', 'source']
    for col in text_columns:
        df[col] = df[col].apply(clean_text)
    
    
    df['publication_date'] = pd.to_datetime(df['publication_date'], errors='coerce')
    
    
    def clean_keywords(keywords):
        if isinstance(keywords, list):
            return [clean_text(kw) for kw in keywords if clean_text(kw)]
        return []
    
    df['keywords'] = df['keywords'].apply(clean_keywords)
    
    
    def clean_subject_areas(areas):
        if not isinstance(areas, list):
            return []
        cleaned = []
        for area in areas:
            name = clean_text(area.get('name', ''))
            level = area.get('level', 0)
            if name:
                cleaned.append({'name': name, 'level': level})
        return cleaned
    
    df['subject_areas'] = df['subject_areas'].apply(clean_subject_areas)
    
    
    affiliation_id_map = {}
    affiliation_details = []
    
    
    for _, row in df.iterrows():
        if not isinstance(row['affiliations'], list):
            continue
        for aff in row['affiliations']:
            institution = clean_text(aff.get('institution', ''))
            if institution and institution not in affiliation_id_map:
                aff_id = len(affiliation_id_map) + 1
                affiliation_id_map[institution] = aff_id
                affiliation_details.append({
                    'affiliation_id': aff_id,
                    'institution': institution,
                    'country': clean_text(aff.get('country', '')),
                    'scopus_affiliation_id': aff.get('scopus_affiliation_id')
                })
    
    
    affiliations_df = pd.DataFrame(affiliation_details)
    
    
    authors_data = []
    for _, row in df.iterrows():
        if not isinstance(row['authors'], list):
            continue
        
        normalized_authors = normalize_authors(row['authors'], affiliation_id_map)
        for author in normalized_authors:
            author['publication_scopus_id'] = row['scopus_id']
            authors_data.append(author)
    
    authors_df = pd.DataFrame(authors_data)
    
    
    relations = []
    for _, author_row in authors_df.iterrows():
        pub_id = author_row['publication_scopus_id']
        author_name = author_row['name']
        
        
        if author_row['principal_affiliation_id']:
            relations.append({
                'publication_scopus_id': pub_id,
                'author_name': author_name,
                'affiliation_id': author_row['principal_affiliation_id'],
                'is_primary': True
            })
        
        
        for aff_id in author_row['other_affiliation_ids']:
            relations.append({
                'publication_scopus_id': pub_id,
                'author_name': author_name,
                'affiliation_id': aff_id,
                'is_primary': False
            })
    
    relations_df = pd.DataFrame(relations)
    
    
    publications_df = df[[
        'scopus_id', 'title', 'abstract', 'publication_name', 
        'doi', 'publication_date', 'citation_count', 'source'
    ]].copy()
    
    
    publications_df['keyword_count'] = df['keywords'].apply(len)
    publications_df['subject_area_count'] = df['subject_areas'].apply(len)
    
    return {
        'publications': publications_df,
        'affiliations': affiliations_df,
        'authors': authors_df,
        'relations': relations_df
    }


if __name__ == "__main__":
    cleaned_data = process_json_data('./enhanced_publication_data_5.json')
    
    # Save to CSV files
    cleaned_data['publications'].to_csv('publications_clean.csv', index=False)
    cleaned_data['affiliations'].to_csv('affiliations_clean.csv', index=False)
    cleaned_data['authors'].to_csv('authors_clean.csv', index=False)
    cleaned_data['relations'].to_csv('author_affiliation_relations_clean.csv', index=False)
    
    print("Data cleaning and normalization complete. Files saved:")
    print("- publications_clean.csv")
    print("- affiliations_clean.csv")
    print("- authors_clean.csv")
    print("- author_affiliation_relations_clean.csv")