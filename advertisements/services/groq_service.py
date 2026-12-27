import json
import logging


from django.conf import settings
from groq import Groq

logger = logging.getLogger(__name__)

class GroqConfigurationError(Exception):
    """Raised when there is a configuration error with the Groq API."""
    pass

class GroqGenerationError(Exception):
    """Raised when there is an error during content generation using the Groq API."""
    pass

def generate_advertisement_content(category, details):
    """
    Generates advertisement content using the Groq API based on the provided category and details.
    
    Returns:
        {
            "title" : "...",
            "description" : "..."
        }
    """
    
    api_key = getattr(settings, "GROQ_API_KEY", None)
    model = getattr(settings, "GROQ_MODEL", None)
    
    if not api_key:
        raise GroqConfigurationError(
            "Groq API key is not configured"
        )
        
    if not model:
        raise GroqConfigurationError(
            "Groq model is not configured."
        )

    if category not in ("car", "property"):
        raise GroqGenerationError(
            "AI generation is supported only for cars and properties."
        )

    if not isinstance(details, dict):
        raise GroqGenerationError(
            "Advertisement details must be a valid object."
        )
    
    
    if category == "car":
        category_instruction = """
        Generate an attractive car advertisement.

        Focus on:
        - Vehicle make and model
        - Manufacturing year
        - Variant
        - Fuel type
        - Transmission
        - Kilometres driven
        - Vehicle condition
        - Ownership details
        """

    else:
        category_instruction = """
        Generate an attractive property advertisement.

        Focus on:
        - Property type
        - Location
        - Property size
        - Bedrooms and bathrooms
        - Furnishing status
        - Amenities
        - Property condition
        - Suitable buyer or tenant
        """

    prompt = f"""
    You are an expert advertisement content writer for Discuss,
    an Indian marketplace platform.

    Generate professional, attractive and readable advertisement
    content using the supplied information.

    Category: {category}

    Advertisement details:
    {json.dumps(details, ensure_ascii=False, indent=2)}

    Instructions:
    {category_instruction}

    Important rules:
    1. Use only information provided in the advertisement details.
    2. Never invent specifications, features, prices or locations.
    3. Do not assume missing information.
    4. Write a concise, attractive title.
    5. Write a detailed but easy-to-read description.
    6. Avoid unnecessary emojis and exaggerated claims.
    7. Return valid JSON only.

    Required JSON structure:
    {{
        "title": "Advertisement title",
        "description": "Advertisement description"
    }}
    """

    try:
        client = Groq(api_key=api_key)

        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You generate accurate marketplace "
                        "advertisement content. Return valid JSON only."
                    ),
                },
                {
                    "role": "user",
                    "content": prompt,
                },
            ],
            temperature=0.7,
            max_completion_tokens=1200,
            response_format={"type": "json_object"},
        )

        content = response.choices[0].message.content

        if not content:
            raise GroqGenerationError(
                "Groq returned an empty response."
            )

        result = json.loads(content)

        title = result.get("title")
        description = result.get("description")

        if not isinstance(title, str) or not title.strip():
            raise GroqGenerationError(
                "Generated advertisement title is invalid."
            )

        if not isinstance(description, str) or not description.strip():
            raise GroqGenerationError(
                "Generated advertisement description is invalid."
            )

        return {
            "title": title.strip(),
            "description": description.strip(),
        }

    except (GroqConfigurationError, GroqGenerationError):
        raise

    except Exception as exc:
        logger.exception("Groq advertisement generation failed.")

        raise GroqGenerationError(
            "Unable to generate advertisement content. Please try again."
        ) from exc
        
    
    
    