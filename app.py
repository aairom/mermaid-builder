import subprocess
import os
import requests
import json
import re

# --- Configuration ---
OLLAMA_API_URL = "http://localhost:11434/api/chat"
# OLLAMA_MODEL = "granite3.3" 
OLLAMA_MODEL = "granite4" 

def check_mmdc_installed():
    """
    Checks if the 'mmdc' command-line tool is installed and accessible.
    Provides instructions if not found.
    """
    try:
        subprocess.run(['mmdc', '--version'], check=True, capture_output=True)
        print("Mermaid CLI (mmdc) is installed and ready.")
        return True
    except FileNotFoundError:
        print("Error: Mermaid CLI (mmdc) not found.")
        print("Please install it by running: npm install -g @mermaid-js/mermaid-cli")
        return False
    except subprocess.CalledProcessError as e:
        print(f"Error checking mmdc version: {e}")
        print(f"Stderr: {e.stderr.decode()}")
        return False

# ------------------------------------------------------------------
# CRITICAL FIX: Function to clean Mermaid code (Defensive Line-by-Line Rebuild)
# ------------------------------------------------------------------
def clean_mermaid_code(code_string):
    """
    Normalizes ALL whitespace (including non-breaking spaces) to a single ASCII space,
    then uses str.splitlines() to safely rebuild the structure without collapsing tokens.
    """
    # 1. Normalize all non-newline whitespace characters (including U+00A0 and tabs) 
    # to a single standard ASCII space.
    cleaned_code = re.sub(r'[^\S\n]+', ' ', code_string)
    
    # 2. Replace carriage return (\r) to ensure clean line endings.
    cleaned_code = cleaned_code.replace('\r', '') 
    
    lines = cleaned_code.splitlines()
    rebuilt_lines = []

    for line in lines:
        # Strip leading/trailing standard ASCII spaces from each line.
        stripped_line = line.strip()
        
        if stripped_line:
            rebuilt_lines.append(stripped_line)
        elif rebuilt_lines and rebuilt_lines[-1] != '':
            # Preserve a single blank line between structural blocks (e.g., after 'end').
            rebuilt_lines.append('')
    
    final_code = '\n'.join(rebuilt_lines)
    
    # 3. Final safety check: Fix the specific token-joining error shown in the output.
    # Finds a closing bracket ']' followed by a token and forces a newline.
    final_code = re.sub(r'(\])([A-Za-z0-9])', r'\1\n\2', final_code)

    return final_code.strip()
# ------------------------------------------------------------------


def call_ollama_granite(user_prompt):
    """
    Calls the local Ollama instance with the Granite 3.3 model to generate a Mermaid flowchart definition.
    """
    system_message_content = (
        "You are an expert in Mermaid diagram syntax. "
        "Your task is to convert natural language descriptions into valid Mermaid flowchart definitions. "
        "The output MUST be ONLY the Mermaid code block, enclosed in triple backticks and 'mermaid' language tag. "
        "Ensure the generated diagram is a flowchart (graph TD or LR)."
    )

    messages = [
        {"role": "control", "content": "thinking"},
        {"role": "system", "content": system_message_content},
        {"role": "user", "content": user_prompt}
    ]

    payload = {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False
    }

    headers = {'Content-Type': 'application/json'}

    try:
        print(f"Calling Ollama with model: {OLLAMA_MODEL} and thinking control...")
        response = requests.post(OLLAMA_API_URL, headers=headers, data=json.dumps(payload))
        response.raise_for_status()

        result = response.json()
        generated_content = result.get("message", {}).get("content", "").strip()

        match = re.search(r"```mermaid\n(.*?)\n```", generated_content, re.DOTALL)
        if match:
            mermaid_code = match.group(1).strip()
            mermaid_code = clean_mermaid_code(mermaid_code)
            print("Successfully extracted and cleaned Mermaid code from LLM response.")
            return mermaid_code
        else:
            print("Warning: Could not find a valid Mermaid code block in the LLM's response.")
            return None

    except requests.exceptions.ConnectionError:
        print(f"Error: Could not connect to Ollama server at {OLLAMA_API_URL}.")
        return None
    except requests.exceptions.RequestException as e:
        print(f"Error calling Ollama API: {e}")
        return None
    except json.JSONDecodeError:
        print("Error: Could not decode JSON response from Ollama.")
        return None
    except Exception as e:
        print(f"An unexpected error occurred during Ollama call: {e}")
        return None

def translate_mermaid_to_image(mermaid_definition, output_filename, output_format='png'):
    """
    Translates a Mermaid definition string into an image file (PNG or SVG).
    """
    if not check_mmdc_installed():
        return False

    supported_formats = ['png', 'svg']
    if output_format.lower() not in supported_formats:
        print(f"Error: Unsupported output format '{output_format}'.")
        return False

    temp_mermaid_file = "temp_mermaid_diagram.mmd"
    output_file_full_path = f"{output_filename}.{output_format}"
    
    try:
        with open(temp_mermaid_file, "w", encoding='utf-8') as f:
            f.write(mermaid_definition)

        command = [
            'mmdc',
            '-i', temp_mermaid_file,
            '-o', output_file_full_path
        ]

        print(f"Executing command: {' '.join(command)}")
        process = subprocess.run(command, capture_output=True, text=True, check=True)

        print(f"Successfully translated Mermaid to {output_file_full_path}")
        return True

    except subprocess.CalledProcessError as e:
        print(f"Error translating Mermaid: {e}")
        print(f"mmdc stdout:\n{e.stdout}")
        print(f"mmdc stderr:\n{e.stderr}")
        return False
    except Exception as e:
        print(f"An unexpected error occurred during image generation: {e}")
        return False
    finally:
        if os.path.exists(temp_mermaid_file):
            os.remove(temp_mermaid_file)

def main():
    """
    Main function to run the interactive Mermaid diagram generator.
    """
    print("Welcome to my Ollama-powered Mermaid Diagram Generator! 🎨")
    print("You can either describe a flowchart for me to generate,")
    print("or provide a Mermaid definition file from your 'input' folder.")

    while True:
        choice = input("\nDo you want to (1) Describe a flowchart or (2) Provide a Mermaid file? (1/2): ").strip()

        mermaid_code = None
        output_base_name = "generated_flowchart"

        if choice == '1':
            user_description = input("Provide the definition of the flowchart you want to build:\n> ")
            if not user_description.strip():
                print("Description cannot be empty. Please try again.")
                continue
            print("\nGenerating Mermaid definition using Ollama...")
            mermaid_code = call_ollama_granite(user_description)
            output_base_name = "generated_flowchart"
        elif choice == '2':
            input_dir = "input"
            if not os.path.exists(input_dir):
                os.makedirs(input_dir)
                print(f"Created '{input_dir}' directory. Please place your Mermaid files here and try again.")
                continue

            file_name = input(f"Enter the Mermaid file name (e.g., my_diagram.mmd) from the '{input_dir}' folder:\n> ")
            file_path = os.path.join(input_dir, file_name)

            if os.path.exists(file_path):
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        raw_code = f.read()
                        mermaid_code = clean_mermaid_code(raw_code)
                    print(f"Successfully read and cleaned Mermaid definition from '{file_path}'.")
                    output_base_name = os.path.splitext(file_name)[0]
                except Exception as e:
                    print(f"Error reading file '{file_path}': {e}")
                    continue
            else:
                print(f"Error: File '{file_path}' not found. Please ensure it exists in the '{input_dir}' folder.")
                continue
        else:
            print("Invalid choice. Please enter '1' or '2'.")
            continue

        if mermaid_code:
            print("\n--- Cleaned Mermaid Definition ---")
            print(mermaid_code)
            print("----------------------------------")

            print(f"\nAttempting to generate images: {output_base_name}.png and {output_base_name}.svg")

            png_success = translate_mermaid_to_image(mermaid_code, output_base_name, "png")
            svg_success = translate_mermaid_to_image(mermaid_code, output_base_name, "svg")

            if png_success and svg_success:
                print(f"\n✅ Successfully created '{output_base_name}.png' and '{output_base_name}.svg'")
            else:
                print("\n❌ Image generation failed for one or both formats. Please check the errors above.")
        else:
            print("\n⚠️ Failed to get Mermaid code. Please check your input, Ollama connection, or LLM response.")

        another = input("\nDo you want to generate another diagram? (yes/no): ").lower()
        if another != 'yes':
            print("Exiting. Goodbye! 👋")
            break

if __name__ == "__main__":
    main()