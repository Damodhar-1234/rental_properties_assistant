import os
from crewai import LLM
from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task
from crewai_tools import (
	SerperDevTool
)





@CrewBase
class RentalPropertyResearchRecommendationSystemCrew:
    """RentalPropertyResearchRecommendationSystem crew"""

    
    @agent
    def real_estate_property_researcher(self) -> Agent:
        
        return Agent(
            config=self.agents_config["real_estate_property_researcher"],
            
            
            tools=[
				SerperDevTool()
            ],
            reasoning=False,
            max_reasoning_attempts=None,
            inject_date=True,
            allow_delegation=False,
            max_iter=25,
            max_rpm=None,
            max_execution_time=None,
            llm=LLM(
                model="gpt-4o",
                temperature=0.7,
            ),
        )
    
    @agent
    def property_analyst_and_advisor(self) -> Agent:
        
        return Agent(
            config=self.agents_config["property_analyst_and_advisor"],
            
            
            tools=[

            ],
            reasoning=False,
            max_reasoning_attempts=None,
            inject_date=True,
            allow_delegation=False,
            max_iter=25,
            max_rpm=None,
            max_execution_time=None,
            llm=LLM(
                model="gpt-4o",
                temperature=0.7,
            ),
        )
    

    
    @task
    def research_rental_properties(self) -> Task:
        return Task(
            config=self.tasks_config["research_rental_properties"],
            markdown=False,
        )
    
    @task
    def analyze_and_recommend_properties(self) -> Task:
        return Task(
            config=self.tasks_config["analyze_and_recommend_properties"],
            markdown=False,
        )
    

    @crew
    def crew(self) -> Crew:
        """Creates the RentalPropertyResearchRecommendationSystem crew"""
        return Crew(
            agents=self.agents,  # Automatically created by the @agent decorator
            tasks=self.tasks,  # Automatically created by the @task decorator
            process=Process.sequential,
            verbose=True,
        )
