# AI Research Assistant with Multi-Agent Workflows

## Architecture

![Project DeepDive 7-Stage ADK Architecture](docs/projectDiagram.webp)
A hands-on project demonstrating **agentic AI workflow patterns** using **Google's Agent Development Kit (ADK)**.

## Prerequisites & Setup

1. Activate your Python virtual environment from the `agents/` directory:
   ```bash
   source venv/bin/activate

## Testing Your Implementation

### Run the Complete Workflow

```bash
python researchAgent/main.py
```

### Test with Custom Research Queries

```bash
export RESEARCH_QUERY="What are the smartest birds on the planet?"
python main.py
```

Or edit the `queries` list in `main.py` to add your own research topics.

### Expected Output

If your implementation is correct, you should see:

1. All 7 stages execute successfully
2. LoopAgent, ParallelAgent, and SequentialAgent objects created
3. LLM output from Gemini
4. Performance evaluation metrics displayed
5. A generated `research_report.md` file with comprehensive findings
### Notes
1. End-to-end runs can take several minutes (~180-200s) due to synchronous generate_content calls inside parallel source gathering and aggregation.

2. Minor reporting quirks to keep in mind around the closing execution summary/methodology section.