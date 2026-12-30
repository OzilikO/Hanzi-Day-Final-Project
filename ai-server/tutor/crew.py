"""The tutor agent, built with CrewAI like in Week 12.

The agent and its two tasks are described in config/*.yaml.
"""

from crewai import LLM, Agent, Crew, Task
from crewai.project import CrewBase, agent, crew, task
from pydantic import BaseModel, Field

from tutor.course import Course
from tutor.learner import Learner
from tutor.plan import KINDS, Plan, Step
from tutor.tools import tools_for

MAX_ROUNDS = 8  # tool calls plus the answer


class StepAnswer(BaseModel):
    kind: str = Field(description=f"one of: {', '.join(KINDS)}")
    word: str = Field(
        "",
        description="the Chinese characters of the word, nothing else. Every kind "
        "needs it, also find (the object to look for); only review has none",
    )
    reason: str = Field(description="one short sentence for the learner")


class PlanAnswer(BaseModel):
    topic: str
    message: str
    steps: list[StepAnswer]


@CrewBase
class TutorCrew:
    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    def __init__(self, learner: Learner, course: Course, llm: LLM, seconds: int):
        self.learner = learner
        self.course = course
        self.llm = llm
        self.seconds = seconds

    @agent
    def tutor(self) -> Agent:
        return Agent(
            config=self.agents_config["tutor"],
            tools=tools_for(self.learner, self.course),
            llm=self.llm,
            max_iter=MAX_ROUNDS,
            max_execution_time=self.seconds,
            allow_delegation=False,
        )

    @task
    def plan_task(self) -> Task:
        return Task(config=self.tasks_config["plan_task"], output_pydantic=PlanAnswer)

    @task
    def chat_task(self) -> Task:
        return Task(config=self.tasks_config["chat_task"])

    @crew
    def crew(self) -> Crew:
        return Crew(agents=self.agents, tasks=self.tasks)

    def _run(self, wanted: Task, **inputs: str):
        # One task per request: a plan or a chat answer.
        small = Crew(agents=[wanted.agent], tasks=[wanted])
        return small.kickoff(inputs={"level": self.learner.level, **inputs})

    def plan(self) -> Plan:
        kinds = "\n".join(f"- {kind}: {text}" for kind, text in KINDS.items())
        answer = self._run(self.plan_task(), kinds=kinds).pydantic
        return Plan(
            answer.topic,
            answer.message,
            tuple(Step(s.kind, s.reason, s.word) for s in answer.steps),
        )

    def chat(self, conversation: str) -> str:
        return self._run(self.chat_task(), conversation=conversation).raw.strip()
