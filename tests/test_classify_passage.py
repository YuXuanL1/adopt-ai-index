"""Offline unit tests, no external LLM requests."""
import csv
import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from part3_classify_passage import (Rules, RulesError, ClassificationError,
    classify_passage, validate_classification, coding_sheet_fields, build_prompt)

@pytest.fixture
def rules(tmp_path):
    data = tmp_path / 'data'
    data.mkdir()
    tables = {
        'taxonomy.csv': [
            {'category_id':'C01','category':'Fraud & KYC','definition':'Firm fraud use','include_rules':'firm fraud model','exclude_rules':'attacks by criminals','allowed_framing':'talk;plan;use'},
            {'category_id':'C12','category':'AI risk','definition':'Risks caused by AI','include_rules':'AI threats','exclude_rules':'AI used to fight fraud','allowed_framing':'talk'},
            {'category_id':'C00','category':'Context only','definition':'Not firm use','include_rules':'third party','exclude_rules':'firm use','allowed_framing':'talk'},
        ],
        'framing_rules.csv': [
            {'framing':'talk','definition':'no firm use or concrete plan','decision_rules':'AI used by criminals'},
            {'framing':'plan','definition':'concrete plan or pilot','decision_rules':'piloting does not prove operational use'},
            {'framing':'use','definition':'in operation','decision_rules':'deployed and in use'},
        ],
        'specificity_rubric.csv': [
            {'score':i,'label':str(i),'definition':f'score {i}','required_elements':str(i)} for i in range(1,6)
        ],
    }
    for name, rows in tables.items():
        with (data / name).open('w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    return Rules.load(data)


def result(text, category='C01', framing='use', specificity=3):
    return {'category':category,'framing':framing,'specificity':specificity,
            'evidence_quote':text,'rationale':'Evidence supports the assigned labels.'}


def test_use_label_and_gold_sheet_mapping(rules):
    sentence='We use AI to detect suspicious transactions.'
    out=classify_passage(sentence, lambda prompt, schema: result(sentence), rules)
    assert coding_sheet_fields(out)['category']=='C01'
    assert 'C12' in build_prompt(sentence,rules)


def test_invalid_category_framing_pair_is_rejected(rules):
    sentence='Criminals use AI to attack customers.'
    with pytest.raises(ClassificationError,match='Invalid pair'):
        validate_classification(result(sentence,category='C12',framing='use'),sentence,rules)


def test_invalid_pair_retried_and_corrected(rules):
    sentence='Criminals use AI to attack customers.'
    calls=iter([result(sentence,category='C12',framing='use'),result(sentence,category='C12',framing='talk')])
    out=classify_passage(sentence,lambda prompt,schema:next(calls),rules)
    assert out['framing']=='talk'


def test_c00_requires_talk_and_specificity_one(rules):
    sentence='Macro investment in AI is increasing.'
    with pytest.raises(ClassificationError,match='specificity 1'):
        validate_classification(result(sentence,'C00','talk',4),sentence,rules)
    assert validate_classification(result(sentence,'C00','talk',1),sentence,rules)['specificity']==1


def test_quote_must_be_verbatim(rules):
    with pytest.raises(ClassificationError,match='substring'):
        validate_classification(result('invented quote'),'Actual source passage',rules)


def test_missing_rules_fail_closed(tmp_path):
    with pytest.raises(RulesError,match='Missing'):
        Rules.load(tmp_path)


def test_schema_does_not_allow_extra_fields(rules):
    x=result('A')
    x['bonus']=123
    with pytest.raises(ClassificationError,match='exactly'):
        validate_classification(x,'A',rules)


def test_batch_skips_duplicates_preserves_ids_and_review_status(rules):
    from part3_classify_batch import process_rows
    rows = [
        {'passage_id':'p1','firm_id':'jpm','quarter':'2025Q4','form':'10-K','text':'We use AI for fraud.','dup_of':''},
        {'passage_id':'p2','firm_id':'jpm','quarter':'2025Q4','form':'10-K','text':'We use AI for fraud.','dup_of':'p1'},
        {'passage_id':'p3','firm_id':'jpm','quarter':'2025Q4','form':'10-K','text':'We mention AI.','dup_of':''},
    ]
    def predict(passage):
        if passage.startswith('We mention'):
            raise ClassificationError('review needed')
        return validate_classification(result(passage),passage,rules)
    output = process_rows(rows,predict)
    assert len(output)==2
    assert output[0]['passage_id']=='p1' and output[0]['status']=='classified'
    assert output[1]['passage_id']=='p3' and output[1]['status']=='needs_review'
