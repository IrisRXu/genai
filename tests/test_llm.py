"""Exercise the real SDK types with a mocked transport; no ADC or paid calls."""
import unittest
from unittest.mock import patch

from core.llm import VertexModelClient
from core.schemas import TokenUsage

try:
    from google.genai import types
except ImportError:
    types = None


@unittest.skipIf(types is None, 'Install the pinned google-genai dependency')
class VertexClientTests(unittest.TestCase):
    def setUp(self):
        patcher = patch('google.genai.Client')
        self.factory = patcher.start()
        self.addCleanup(patcher.stop)
        self.transport = self.factory.return_value
        self.llm = VertexModelClient()
        self.addCleanup(self.llm.close)
        self.messages = [{'role': 'user', 'content': 'Calculate 2+2'}]
        self.transport.models.generate_content.return_value = self.response()

    def response(self, usage=None, text='{"answer":4}'):
        return types.GenerateContentResponse(
            model_version='returned-test-version',
            usage_metadata=usage,
            candidates=[types.Candidate(
                content=types.Content(role='model', parts=[types.Part(text=text)]),
                finish_reason='STOP',
            )],
        )

    def test_adc_configuration_and_no_hidden_extra_requests(self):
        kwargs = self.factory.call_args.kwargs
        self.assertTrue(kwargs['vertexai'])
        self.assertEqual(kwargs['project'], 'genai-516923')
        self.assertEqual(kwargs['location'], 'global')
        self.assertEqual(kwargs['http_options'].retry_options.attempts, 1)
        self.assertEqual(kwargs['http_options'].timeout, 120_000)
        self.llm.generate(self.messages)
        self.transport.models.generate_content.assert_called_once()
        config = self.transport.models.generate_content.call_args.kwargs['config']
        self.assertFalse(config.automatic_continuation)
        self.assertTrue(config.automatic_function_calling.disable)
        self.assertEqual(config.candidate_count, 1)

    def test_usage_and_model_identity_are_preserved_without_double_counting(self):
        usage = types.GenerateContentResponseUsageMetadata(
            prompt_token_count=10, candidates_token_count=4,
            thoughts_token_count=6, total_token_count=20,
            cached_content_token_count=2,
        )
        self.transport.models.generate_content.return_value = self.response(usage)
        result = self.llm.generate(self.messages)
        self.assertIsNone(result.error)
        self.assertEqual(result.text, '{"answer":4}')
        self.assertEqual(result.usage, TokenUsage(10, 4, 6, 20))
        self.assertEqual(result.raw_usage, usage.model_dump(mode='json'))
        self.assertEqual(result.requested_model, 'gemini-3.5-flash-lite')
        self.assertEqual(result.returned_model, 'returned-test-version')
        self.assertGreaterEqual(result.duration_seconds, 0)

    def test_missing_usage_fields_remain_unknown(self):
        self.assertEqual(self.llm.generate(self.messages).usage, TokenUsage())
        self.transport.models.generate_content.return_value = self.response(
            types.GenerateContentResponseUsageMetadata(prompt_token_count=0),
        )
        result = self.llm.generate(self.messages)
        self.assertEqual(result.usage.input_tokens, 0)
        self.assertIsNone(result.usage.output_tokens)
        self.assertIsNone(result.usage.thinking_tokens)
        self.assertIsNone(result.usage.total_tokens)

    def test_multiturn_roles_and_json_schema(self):
        messages = [
            {'role': 'system', 'content': 'Use Python'},
            {'role': 'user', 'content': 'Task'},
            {'role': 'assistant', 'content': '{"action":"execute","code":"bad()"}'},
            {'role': 'user', 'content': 'NameError'},
        ]
        schema = {'type': 'object', 'properties': {'action': {'type': 'string'}}}
        self.llm.generate(messages, schema, {'max_output_tokens': 128})
        request = self.transport.models.generate_content.call_args.kwargs
        self.assertEqual([c.role for c in request['contents']], ['user', 'model', 'user'])
        self.assertEqual(request['contents'][-1].parts[0].text, 'NameError')
        self.assertEqual(request['config'].system_instruction, 'Use Python')
        self.assertEqual(request['config'].response_mime_type, 'application/json')
        self.assertEqual(request['config'].response_json_schema, schema)
        self.assertEqual(request['config'].max_output_tokens, 128)
        self.assertEqual(self.llm.generation_settings, {})

    def test_api_error_is_returned_and_not_retried(self):
        self.transport.models.generate_content.side_effect = TimeoutError('test timeout')
        result = self.llm.generate(self.messages)
        self.assertIn('TimeoutError', result.error)
        self.assertEqual(result.text, '')
        self.assertEqual(result.usage, TokenUsage())
        self.assertEqual(result.raw_usage, {})
        self.assertGreaterEqual(result.duration_seconds, 0)
        self.transport.models.generate_content.assert_called_once()

    def test_invalid_inputs_never_make_a_request(self):
        for messages in ([], [{'role': 'tool', 'content': 'x'}],
                         [{'role': 'user', 'content': ''}],
                         [{'role': 'system', 'content': 'system only'}],
                         [{'role': 'user', 'content': 'x'}, {'role': 'system', 'content': 'late'}]):
            with self.subTest(messages=messages), self.assertRaises(ValueError):
                self.llm.generate(messages)
        with self.assertRaises(ValueError):
            self.llm.generate(self.messages, settings={'http_options': {'retry_options': {'attempts': 5}}})
        self.transport.models.generate_content.assert_not_called()

    def test_thought_parts_are_not_exposed(self):
        response = self.response()
        response.candidates[0].content.parts.insert(0, types.Part(text='private text', thought=True))
        self.transport.models.generate_content.return_value = response
        self.assertEqual(self.llm.generate(self.messages).text, '{"answer":4}')

    def test_empty_or_blocked_responses_preserve_usage_and_fail_without_retry(self):
        usage = types.GenerateContentResponseUsageMetadata(prompt_token_count=10)
        response = types.GenerateContentResponse(
            usage_metadata=usage,
            prompt_feedback=types.GenerateContentResponsePromptFeedback(block_reason='SAFETY'),
        )
        self.transport.models.generate_content.return_value = response
        result = self.llm.generate(self.messages)
        self.assertIn('EmptyModelResponse', result.error)
        self.assertEqual(result.usage.input_tokens, 10)
        self.transport.models.generate_content.assert_called_once()

    def test_context_manager_closes_connections(self):
        with self.llm:
            pass
        self.transport.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
