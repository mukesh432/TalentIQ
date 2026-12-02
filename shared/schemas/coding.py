from datetime import datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field


class CodingLanguage(str, Enum):
    PYTHON = "python"
    JAVASCRIPT = "javascript"
    JAVA = "java"
    CPP = "cpp"


class TestCaseItem(BaseModel):
    input_data: str
    expected_output: str
    is_hidden: bool = False


class CodingProblemAI(BaseModel):
    title: str
    difficulty: str = "Medium"
    topic: str = "Arrays"
    mode: str = "standard"
    problem_statement: str
    input_format: str = "Read input from standard input (stdin)."
    output_format: str = "Print the result to standard output (stdout)."
    examples: List[str] = Field(default_factory=list)
    constraints: List[str] = Field(default_factory=list)
    starter_code: str
    function_name: str = "solve"
    test_cases: List[TestCaseItem] = Field(default_factory=list)
    hints: List[str] = Field(default_factory=list)
    bug_explanation: Optional[str] = None


class CodingProblemOut(CodingProblemAI):
    id: str
    language: CodingLanguage
    created_at: datetime


class CodeSubmissionRequest(BaseModel):
    problem_id: str
    language: CodingLanguage
    source_code: str = Field(..., min_length=1, max_length=20000)


class TestCaseResult(BaseModel):
    case_number: int
    passed: bool
    is_hidden: bool = False
    input_data: str
    expected_output: str
    actual_output: str
    error: Optional[str] = None
    execution_time_ms: float = 0.0


class CodeAIFeedbackAI(BaseModel):
    time_complexity: str = "O(n)"
    space_complexity: str = "O(1)"
    code_quality_score: float = Field(default=7.0, ge=0.0, le=10.0)
    strengths: List[str] = Field(default_factory=list)
    improvements: List[str] = Field(default_factory=list)
    overall_feedback: str = ""


class CodeExecutionResult(BaseModel):
    problem_id: str
    language: CodingLanguage
    total_cases: int
    passed_cases: int
    all_passed: bool
    results: List[TestCaseResult]
    ai_feedback: CodeAIFeedbackAI
    submitted_at: datetime
