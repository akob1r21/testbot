import os
import json
import logging
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)

logger = logging.getLogger(__name__)

async def analyze_submission(homework_prompt: str, student_code: str):
    """
    Evaluates the student's code out of 5 and provides detailed reasonings.
    Returns a dict with 'final_score' (int) and 'analysis' (str).
    """
    system_prompt = (
        "You are an expert programming teacher evaluating a student's homework submission.\n"
        "You are provided with the original task description and the student's code.\n\n"
        "Evaluation Instructions:\n"
        "1. Evaluate the CODE objectively. Determine exactly what percentage of the task was correctly implemented.\n"
        "2. Give a 'final_score' from 1 to 5 based on how well the code completes the task. If they did more than 80% correctly, give them a 5. For missing pieces, scale down appropriately.\n"
        "3. Provide a detailed 'analysis' explaining the reasoning behind the score. Tell them what they did right, and explicitly mention what they missed or did wrong.\n\n"
        "You MUST return ONLY a JSON object with this exact structure:\n"
        "{\n"
        '  "final_score": 4,\n'
        '  "analysis": "You completed the main logic well, but missed the edge case handling for X. Because of this, your score is 4. Good job on Y!"\n'
        "}"
    )

    user_prompt = (
        f"HOMEWORK TASK:\n{homework_prompt}\n\n"
        f"STUDENT SUBMISSION:\n{student_code}"
    )

    try:
        if not GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY is not set.")
            
        model = genai.GenerativeModel("gemini-2.5-flash", system_instruction=system_prompt)
        response = await model.generate_content_async(
            user_prompt,
            generation_config=genai.types.GenerationConfig(
                temperature=0.2,
                response_mime_type="application/json"
            )
        )
        
        result_text = response.text
        return json.loads(result_text)
    except Exception as e:
        logger.error(f"Error calling Gemini API for verification: {e}")
        return {
            "final_score": 0, 
            "analysis": "Error during evaluation."
        }
