# Offline AI Chat

A small Windows desktop chat app that sends prompts to a model running locally
in Ollama. It does not use the ChatGPT service or send chat content to the
internet.

## Run

1. Install Ollama and download a model once while internet is available. For
   example, `ollama pull qwen2.5:3b`.
2. Start Ollama.
3. Double-click `run.bat`, or run `python app.py` from this folder.
4. Choose an installed model, type a message, and press **Send** or Ctrl+Enter.

Once the model is downloaded, disconnecting from the internet does not prevent
chatting. This workspace has been set up to use the already-installed
`qwen2.5:3b` model. Model responses may take longer on computers without a
dedicated GPU.

The app requires Python with Tkinter and Ollama. It uses only Python's standard
library and connects only to Ollama on this computer (`127.0.0.1`). Chat history
is kept in memory for the current app session and is not saved to disk.
