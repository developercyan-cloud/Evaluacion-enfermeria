from pydantic import BaseModel, Field

class LoginInput(BaseModel):
    username: str
    password: str

class SaveAnswer(BaseModel):
    question_id: int
    answer: str = Field(max_length=10000)

class SubmitResult(BaseModel):
    submitted: bool
    correct: int
    incorrect: int
    percentage: float
    open_pending_review: int


class ProfileDecisionInput(BaseModel):
    decision: str = Field(pattern="^(accepted|declined)$")
