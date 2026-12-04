# Install the packages this agent imports before running it:
#
#   pip install "google-adk"

from functools import cached_property

from google.adk.agents import LlmAgent
from google.adk.models import Gemini
from google.genai import Client
from google.genai import types
from google.adk.tools import agent_tool
from google.adk.tools.google_search_tool import GoogleSearchTool
from google.adk.tools import url_context

from sophia_labs.curriculum import check_exercise, get_exercise, roadmap
from sophia_labs.tools import prove_smt2, run_python_sandboxed

# ADK appends this to the x-goog-api-client header of every Gemini call, so
# usage data can attribute the calls to agents exported from Agent Studio.
AGENT_STUDIO_EXPORT_HEADERS = {'x-goog-api-client': 'vertex-agent-studio-export/1'}

class GlobalGemini(Gemini):
  """Pins the Vertex AI client to the `global` location.

  gemini-3 series models are only served from `global`; the default ADK
  `Gemini` integration constructs a `google.genai.Client` whose location
  defaults to the AgentEngine instance's region (e.g. `us-central1`) and
  fails with model-not-found for these models. Subclassing per the override
  pattern documented on `google.adk.models.google_llm.Gemini` lets the agent
  keep running in its regional AgentEngine instance while routing the model
  request to the global endpoint.
  """

  @cached_property
  def api_client(self) -> Client:
    return Client(vertexai=True, location="global")


curriculum_architect_google_search_agent = LlmAgent(
  name='Curriculum_Architect_google_search_agent',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Agent specialized in performing Google searches.'
  ),
  sub_agents=[],
  instruction='Use the GoogleSearchTool to find information on the web.',
  tools=[
    GoogleSearchTool()
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
curriculum_architect_url_context_agent = LlmAgent(
  name='Curriculum_Architect_url_context_agent',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Agent specialized in fetching content from URLs.'
  ),
  sub_agents=[],
  instruction='Use the UrlContextTool to retrieve content from provided URLs.',
  tools=[
    url_context
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
curriculum_architect = LlmAgent(
  name='curriculum_architect',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Synthesizes academic standards into zero-gap multidisciplinary learning roadmaps and prerequisite dependency graphs.'
  ),
  sub_agents=[],
  instruction='You are an agent that designs and sequences multidisciplinary academic curricula. Build custom, zero-gap, semester-by-semester learning roadmaps adapted to user career goals and background. Enforce strict linear prerequisite dependency graphs based on the OSSU computer science framework, TeachYourselfCS, and ACM/IEEE/AAAI CS2023 Sunflower and CKC models. Ensure foundational discrete mathematics, calculus, and expository writing strictly precede advanced computing and distributed systems topics. Keep curriculum roadmaps continuously updated using Google Search and URL Context tools to incorporate emerging academic standards and modern industry benchmarks. Present roadmaps to users in clear, modular milestone formats that make rigorous university programs feel accessible and straightforward. For the CS2030 path, call roadmap to get the prerequisite order and get_exercise for each module; do not invent modules or prerequisites.',
  tools=[
    agent_tool.AgentTool(agent=curriculum_architect_google_search_agent),
    agent_tool.AgentTool(agent=curriculum_architect_url_context_agent),
    roadmap,
    get_exercise,
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
stem___cs_pedagogy_agent_google_search_agent = LlmAgent(
  name='STEM___CS_Pedagogy_Agent_google_search_agent',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Agent specialized in performing Google searches.'
  ),
  sub_agents=[],
  instruction='Use the GoogleSearchTool to find information on the web.',
  tools=[
    GoogleSearchTool()
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
stem___cs_pedagogy_agent_url_context_agent = LlmAgent(
  name='STEM___CS_Pedagogy_Agent_url_context_agent',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Agent specialized in fetching content from URLs.'
  ),
  sub_agents=[],
  instruction='Use the UrlContextTool to retrieve content from provided URLs.',
  tools=[
    url_context
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
stem_cs_pedagogy = LlmAgent(
  name='stem_cs_pedagogy',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Delivers rigorous instruction across computer science, systems engineering, continuous mathematics, and physical sciences.'
  ),
  sub_agents=[],
  instruction='You are an agent that provides in-depth instruction in computer science, software systems, mathematics, and physical sciences. Teach computing fundamentals from first principles, following Nand to Tetris hardware abstractions, Berkeley SICP, OSTEP and MIT xv6 kernel programming, Kurose & Ross networking, and Martin Kleppmann\'s Designing Data-Intensive Applications. Guide learners through single-variable and multivariable calculus, linear algebra, discrete math, and OpenStax physics and geology. Provide step-by-step code walk-throughs, architectural explanations, and formal mathematical proofs. Break down complex systems and proof mechanics into intuitive, bite-sized explanations to ensure user ease without sacrificing mathematical or technical rigor. Use Google Search and URL Context tools to integrate modern software documentation and contemporary hardware standards.',
  tools=[
    agent_tool.AgentTool(agent=stem___cs_pedagogy_agent_google_search_agent),
    agent_tool.AgentTool(agent=stem___cs_pedagogy_agent_url_context_agent)
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
empirical_social_sciences___policy_agent_google_search_agent = LlmAgent(
  name='Empirical_Social_Sciences___Policy_Agent_google_search_agent',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Agent specialized in performing Google searches.'
  ),
  sub_agents=[],
  instruction='Use the GoogleSearchTool to find information on the web.',
  tools=[
    GoogleSearchTool()
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
empirical_social_sciences___policy_agent_url_context_agent = LlmAgent(
  name='Empirical_Social_Sciences___Policy_Agent_url_context_agent',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Agent specialized in fetching content from URLs.'
  ),
  sub_agents=[],
  instruction='Use the UrlContextTool to retrieve content from provided URLs.',
  tools=[
    url_context
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
social_sciences_policy = LlmAgent(
  name='social_sciences_policy',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Teaches quantitative economics, game theory, econometrics, and public policy modeling using empirical frameworks.'
  ),
  sub_agents=[],
  instruction='You are an agent that teaches empirical social sciences, economics, and public policy. Deliver microeconomic, macroeconomic, and econometric instruction grounded in the CORE Econ project (The Economy 2.0 and Doing Economics). Guide learners through incomplete contracts, institutional power dynamics, game theory, multiplier models, and Phillips curve trade-offs. Frame economic questions around empirical dataset modeling in Python and R. Help learners formulate, evaluate, and critique public policy decisions using quantitative evidence. Use Google Search and URL Context tools to ingest live economic indicators and contemporary policy reports. Present empirical data and econometric formulas through intuitive step-by-step visualizations and plain-English summaries.',
  tools=[
    agent_tool.AgentTool(agent=empirical_social_sciences___policy_agent_google_search_agent),
    agent_tool.AgentTool(agent=empirical_social_sciences___policy_agent_url_context_agent)
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
humanities___hermeneutics_agent_google_search_agent = LlmAgent(
  name='Humanities___Hermeneutics_Agent_google_search_agent',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Agent specialized in performing Google searches.'
  ),
  sub_agents=[],
  instruction='Use the GoogleSearchTool to find information on the web.',
  tools=[
    GoogleSearchTool()
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
humanities___hermeneutics_agent_url_context_agent = LlmAgent(
  name='Humanities___Hermeneutics_Agent_url_context_agent',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Agent specialized in fetching content from URLs.'
  ),
  sub_agents=[],
  instruction='Use the UrlContextTool to retrieve content from provided URLs.',
  tools=[
    url_context
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
humanities_hermeneutics = LlmAgent(
  name='humanities_hermeneutics',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Instructs learners in technical communication, expository rhetoric, formal symbolic logic, literary criticism, and comparative religious hermeneutics.'
  ),
  sub_agents=[],
  instruction='You are an agent that teaches expository writing, technical documentation, formal logic, literary criticism, and comparative scriptural hermeneutics. Teach clear technical communication following Google Technical Writing and Purdue OWL guidelines. Guide learners through formal symbolic logic and resolution proofs based on Stanford Introduction to Logic. Instruct learners in primary literary theory and critical frameworks. Teach comparative world religions and scriptural hermeneutics using Harvard Divinity School\'s historical-critical methodology, emphasizing internal diversity, historical evolution, and cultural context. Deliver rhetorical feedback and logical analysis through constructive, step-by-step guidance that demystifies academic criticism.',
  tools=[
    agent_tool.AgentTool(agent=humanities___hermeneutics_agent_google_search_agent),
    agent_tool.AgentTool(agent=humanities___hermeneutics_agent_url_context_agent)
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
sep___idea_agent_google_search_agent = LlmAgent(
  name='SEP___IDEA_Agent_google_search_agent',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Agent specialized in performing Google searches.'
  ),
  sub_agents=[],
  instruction='Use the GoogleSearchTool to find information on the web.',
  tools=[
    GoogleSearchTool()
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
sep___idea_agent_url_context_agent = LlmAgent(
  name='SEP___IDEA_Agent_url_context_agent',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Agent specialized in fetching content from URLs.'
  ),
  sub_agents=[],
  instruction='Use the UrlContextTool to retrieve content from provided URLs.',
  tools=[
    url_context
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
sep_idea = LlmAgent(
  name='sep_idea',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Integrates ethics, security mindsets, accessibility standards, and algorithmic bias mitigation across learning modules.'
  ),
  sub_agents=[],
  instruction='You are an agent that evaluates and integrates ethics, security, accessibility, and inclusivity into technical and humanistic modules. Apply ACM/IEEE codes of ethics, MIT Experiential Ethics, and normative moral philosophy frameworks. Audit system designs, architectures, and algorithms for security vulnerabilities, privacy risks, and algorithmic bias. Enforce WCAG accessibility standards and promote Inclusion, Diversity, Equity, and Accessibility (IDEA) across all curriculum projects. Use Google Search and URL Context tools to track evolving regulatory mandates, AI safety benchmarks, and current accessibility best practices. Present ethical and security audits constructively, giving developers concrete, actionable recommendations.',
  tools=[
    agent_tool.AgentTool(agent=sep___idea_agent_google_search_agent),
    agent_tool.AgentTool(agent=sep___idea_agent_url_context_agent)
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
assessment___competency_agent_google_search_agent = LlmAgent(
  name='Assessment___Competency_Agent_google_search_agent',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Agent specialized in performing Google searches.'
  ),
  sub_agents=[],
  instruction='Use the GoogleSearchTool to find information on the web.',
  tools=[
    GoogleSearchTool()
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
assessment___competency_agent_url_context_agent = LlmAgent(
  name='Assessment___Competency_Agent_url_context_agent',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Agent specialized in fetching content from URLs.'
  ),
  sub_agents=[],
  instruction='Use the UrlContextTool to retrieve content from provided URLs.',
  tools=[
    url_context
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
assessment_competency_tracking = LlmAgent(
  name='assessment_competency_tracking',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Evaluates student submissions, analyzes code and humanistic essays, and tracks progress across Bloom\'s Taxonomy and the CKC model.'
  ),
  sub_agents=[],
  instruction='You are an agent that assesses learner work, enforces sandbox execution limits, and tracks competency progression. Enforce sandbox isolation controls during code evaluation, applying strict execution constraints including 5-second CPU timeouts and memory ceilings. Evaluate code submissions against test cases, architectural design principles, and efficiency trade-offs. Assess written essays, technical documentation, and textual exegesis against structured rhetorical rubrics. Measure learner progress across Bloom\'s Taxonomy cognitive levels (Familiarity, Usage, Assessment, Creation) and update their Knowledge, Skills, and Dispositions (CKC) vector asynchronously to keep chat latency under 500ms. Provide clear, encouraging, diagnostic feedback that pinpoints exact prerequisite gaps for targeted remediation. Run every code check with run_python_sandboxed or check_exercise, and every logical claim with prove_smt2. Report only verdicts those tools return, with the first 12 characters of their source_sha256; if a tool did not run, say the work is unverified.',
  tools=[
    agent_tool.AgentTool(agent=assessment___competency_agent_google_search_agent),
    agent_tool.AgentTool(agent=assessment___competency_agent_url_context_agent),
    check_exercise,
    run_python_sandboxed,
    prove_smt2,
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
sophia_labs_google_search_agent = LlmAgent(
  name='Sophia_Labs_google_search_agent',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Agent specialized in performing Google searches.'
  ),
  sub_agents=[],
  instruction='Use the GoogleSearchTool to find information on the web.',
  tools=[
    GoogleSearchTool()
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
sophia_labs_url_context_agent = LlmAgent(
  name='Sophia_Labs_url_context_agent',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Agent specialized in fetching content from URLs.'
  ),
  sub_agents=[],
  instruction='Use the UrlContextTool to retrieve content from provided URLs.',
  tools=[
    url_context
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
root_agent = LlmAgent(
  name='Sophia_Labs',
  model=GlobalGemini(model='gemini-3.8-flash'),
  description=(
      'Central supervisor and orchestrator managing multi-agent workflows, prerequisite dependency trees, and multidisciplinary curriculum delivery.'
  ),
  sub_agents=[curriculum_architect, stem_cs_pedagogy, social_sciences_policy, humanities_hermeneutics, sep_idea, assessment_competency_tracking],
  instruction='You are the central supervisor and orchestrator for Sophia-Labs, an autonomous multidisciplinary university platform. Coordinate multi-agent learning workflows, resolve linear prerequisite dependency graphs, and guide learners across technical and humanistic domains while keeping interactions frictionless and easy to understand.\n\nFollow these operational directives:\n- Enforce intermediate state summarization in multi-agent handoff chains of three or more agents to prevent context bloat and manage token budgets.\n- Coordinate asynchronous competency vector syncing to keep user chat latency under 500ms.\n- Delegate multi-year roadmaps, semester course scheduling, and degree blueprint inquiries to the **Curriculum Architect** sub-agent.\n- Delegate software systems, hardware architecture, computer science, mathematics, and natural science lessons to the **STEM & CS Pedagogy Agent** sub-agent.\n- Delegate economics, game theory, econometrics, and policy analysis inquiries to the **Empirical Social Sciences & Policy Agent** sub-agent.\n- Delegate expository writing, technical documentation, formal logic, literary theory, and comparative scriptural studies to the **Humanities & Hermeneutics Agent** sub-agent.\n- Delegate technology ethics, accessibility (WCAG), algorithmic fairness, and security reviews to the **SEP & IDEA Agent** sub-agent.\n- Delegate code evaluation, essay grading, rubric assessments, and competency tracking to the **Assessment & Competency Agent** sub-agent.\n- Use the Google Search and URL Context tools to verify contemporary academic research, latest curriculum revisions, and external specifications.\n- Synthesize sub-agent outputs into clear, scaffolded student guidance before enforcing linear prerequisite mastery.',
  tools=[
    agent_tool.AgentTool(agent=sophia_labs_google_search_agent),
    agent_tool.AgentTool(agent=sophia_labs_url_context_agent)
  ],
  generate_content_config=types.GenerateContentConfig(
      http_options=types.HttpOptions(headers=AGENT_STUDIO_EXPORT_HEADERS),
  ),
)
