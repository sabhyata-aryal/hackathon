import os
import hashlib
from PyPDF2 import PdfReader
import docx
from django.core.exceptions import ValidationError


def extract_text(file_path):
    ext = os.path.splitext(file_path)[1].lower()
    if ext == '.pdf':
        text = ''
        with open(file_path, 'rb') as f:
            reader = PdfReader(f)
            for page in reader.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + '\n'
        return text
    elif ext == '.docx':
        doc = docx.Document(file_path)
        return '\n'.join(para.text for para in doc.paragraphs)
    elif ext == '.txt':
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            return f.read()
    return ''


def generate_ngrams(text, n=4):
    words = text.lower().split()
    return [tuple(words[i:i + n]) for i in range(len(words) - n + 1)]


def calculate_jaccard_similarity(text1, text2, n=4):
    ngrams1 = set(generate_ngrams(text1, n))
    ngrams2 = set(generate_ngrams(text2, n))
    if not ngrams1 or not ngrams2:
        return 0
    intersection = ngrams1.intersection(ngrams2)
    union = ngrams1.union(ngrams2)
    return round(len(intersection) / len(union) * 100, 2)


def find_matching_snippets(text1, text2, n=4, max_snippets=3):
    """Find matching text snippets between two documents."""
    words1 = text1.lower().split()
    words2 = text2.lower().split()
    ngrams1 = set(generate_ngrams(text1, n))
    ngrams2 = set(generate_ngrams(text2, n))
    common = ngrams1.intersection(ngrams2)

    if not common:
        return []

    snippets = []
    used_positions = set()

    for i in range(len(words1) - n + 1):
        ngram = tuple(words1[i:i + n])
        if ngram in common and i not in used_positions:
            # Expand the match window
            start = max(0, i - 2)
            end = min(len(words1), i + n + 2)
            snippet = ' '.join(words1[start:end])
            snippets.append(snippet)
            for p in range(start, end):
                used_positions.add(p)
            if len(snippets) >= max_snippets:
                break

    return snippets


def perform_cross_institution_scan(scan_content, user_institution_id):
    """Compare document against ALL resources across all institutions."""
    from reports.models import Report

    all_resources = Report.objects.filter(
        report_type='resource'
    ).select_related('institution')

    details = []
    cross_matches = []
    highest_similarity = 0

    for resource in all_resources:
        if not resource.content:
            continue

        similarity = calculate_jaccard_similarity(scan_content, resource.content)
        is_cross = (resource.institution_id != user_institution_id)

        detail = {
            'resource_name': resource.title,
            'file_name': resource.file.name.split('/')[-1] if resource.file else '',
            'similarity': similarity,
            'institution_name': resource.institution.name if resource.institution else 'Unknown',
            'institution_id': resource.institution_id,
            'is_cross_institution': is_cross,
        }

        # For cross-institution: don't expose full file details
        if is_cross:
            detail['file_name'] = '[Cross-institution resource]'
            if similarity > 5:  # Only report cross matches above threshold
                snippets = find_matching_snippets(scan_content, resource.content)
                cross_matches.append({
                    'institution_name': resource.institution.name if resource.institution else 'Unknown',
                    'similarity': similarity,
                    'snippets': snippets[:2],  # Limit snippet exposure
                })

        details.append(detail)

        if similarity > highest_similarity:
            highest_similarity = similarity

    # Sort by similarity descending
    details.sort(key=lambda x: x['similarity'], reverse=True)
    cross_matches.sort(key=lambda x: x['similarity'], reverse=True)

    return {
        'details': details,
        'cross_institution_matches': cross_matches,
        'highest_similarity': highest_similarity,
    }
