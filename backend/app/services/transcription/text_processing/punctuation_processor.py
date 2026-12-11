from dataclasses import dataclass

from .question_detector import is_question
from .rules import has_complete_statement, insert_list_commas
from .script_preserver import preserve_script, script_types
from .sentence_segmenter import Sentence, segment_sentences


@dataclass(frozen=True)
class TranscriptProcessingResult:
    processed_transcript: str
    sentence_boundaries: list[dict[str, int | str]]
    detected_questions: list[dict[str, int | str]]
    processing_metadata: dict[str, int | bool | list[str] | str]


def _terminal_punctuation(sentence: str) -> str:
    if sentence.endswith(("?", "!", ".", "।")):
        return ""
    if is_question(sentence):
        return "?"
    if has_complete_statement(sentence):
        return "."
    return ""


def process_transcript(raw_transcript: str) -> TranscriptProcessingResult:
    source = preserve_script(raw_transcript or "").strip()
    if not source:
        return TranscriptProcessingResult(
            processed_transcript="",
            sentence_boundaries=[],
            detected_questions=[],
            processing_metadata={
                "changed": False,
                "input_characters": 0,
                "output_characters": 0,
                "scripts": [],
                "rules_applied": [],
            },
        )

    punctuated, comma_inserted = insert_list_commas(source)
    sentences = segment_sentences(punctuated)
    rendered = []
    rules_applied = ["unicode_nfc"] if source != raw_transcript else []
    if comma_inserted:
        rules_applied.append("symptom_list_commas")
    for sentence in sentences:
        ending = _terminal_punctuation(sentence.text)
        if ending:
            rendered.append(sentence.text + ending)
            rules_applied.append(
                "question_mark" if ending == "?" else "sentence_termination"
            )
        else:
            rendered.append(sentence.text)

    processed = " ".join(rendered)
    if len(sentences) > 1:
        rules_applied.append("sentence_segmentation")
    final_sentences = segment_sentences(processed)
    boundaries = [
        {"start": item.start, "end": item.end, "text": item.text}
        for item in final_sentences
    ]
    questions = [
        {"start": item.start, "end": item.end, "text": item.text}
        for item in final_sentences
        if item.text.endswith("?") and is_question(item.text)
    ]
    metadata = {
        "changed": processed != raw_transcript,
        "input_characters": len(raw_transcript),
        "output_characters": len(processed),
        "scripts": sorted(script_types(processed)),
        "rules_applied": sorted(set(rules_applied)),
    }
    return TranscriptProcessingResult(processed, boundaries, questions, metadata)
