/* 供应商预设目录：移植自 Magpie internal/presets（供应商 / 中转 / 本机），一页铺开。
   只含名称、图标、地址与示例模型；密钥永不预置。 */
(function (global) {  // module: 71-vision-presets.js
  var PRESETS = [
    { id: "bailian", kind: "vendor", name: "阿里云百炼", icon: "bailian-color.svg", search: "aliyun alibaba bailian dashscope qwen 阿里云 百炼 通义千问",
      base: "https://dashscope.aliyuncs.com/compatible-mode/v1",
      regions: [
        { id: "cn", name: "国内 DashScope", base: "https://dashscope.aliyuncs.com/compatible-mode/v1", catalog: ["qwen3.5-vl-plus", "qwen-vl-max", "qwen-plus", "qwen-max"] },
        { id: "plan", name: "百炼 Token Plan", base: "https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1", catalog: ["auto", "qwen4-max", "qwen3.8-max", "deepseek-v4.1-flash", "glm-5.4"] },
        { id: "intl", name: "国际 DashScope", base: "https://dashscope-intl.aliyuncs.com/compatible-mode/v1", catalog: ["qwen3.5-vl-plus", "qwen-vl-max", "qwen-plus"] }
      ],
      catalog: [{ id: "qwen3.5-vl-plus", name: "Qwen3.5 VL Plus" }, { id: "qwen-vl-max", name: "Qwen VL Max" }, { id: "qwen-plus", name: "Qwen Plus" }, { id: "qwen-max", name: "Qwen Max" }]
    },
    { id: "qwen", kind: "vendor", name: "通义千问 Qwen", icon: "qwen-color.svg", search: "aliyun alibaba qwen dashscope qwencloud 阿里云 千问",
      base: "https://dashscope.aliyuncs.com/compatible-mode/v1",
      regions: [
        { id: "cn", name: "国内 (.aliyuncs.com)", base: "https://dashscope.aliyuncs.com/compatible-mode/v1" },
        { id: "plan", name: "千问 Token Plan", base: "https://token-plan.maas.qianwenaiapi.com/compatible-mode/v1", catalog: ["auto", "qwen4-max", "qwen3.8-max", "deepseek-v4.1-flash"] },
        { id: "intl", name: "Qwen Cloud 国际", base: "https://ap-southeast-1.maas.qwencloudapi.com/compatible-mode/v1" }
      ],
      catalog: [{ id: "qwen3.5-vl-plus", name: "Qwen3.5 VL Plus" }, { id: "qwen-vl-max", name: "Qwen VL Max" }, { id: "qwen-plus", name: "Qwen Plus" }]
    },
    { id: "volcengine", kind: "vendor", name: "火山方舟 · 豆包", icon: "volcengine-color.svg", search: "bytedance doubao ark volcengine 字节 火山引擎 豆包",
      base: "https://ark.cn-beijing.volces.com/api/v3",
      regions: [
        { id: "api", name: "按量付费", base: "https://ark.cn-beijing.volces.com/api/v3" },
        { id: "coding", name: "Coding Plan", base: "https://ark.cn-beijing.volces.com/api/coding/v3", catalog: ["ark-code-latest", "doubao-seed-2.1-pro", "glm-5.4", "deepseek-v4.1-flash"] },
        { id: "agent", name: "Agent Plan", base: "https://ark.cn-beijing.volces.com/api/plan/v3", catalog: ["ark-code-latest", "doubao-seed-evolving", "doubao-seed-2.1-pro"] }
      ],
      catalog: [{ id: "doubao-seed-2.1-pro", name: "豆包 Seed 2.1 Pro" }, { id: "doubao-1.5-vision-pro", name: "豆包视觉 Pro" }, { id: "doubao-1.5-pro-32k", name: "豆包 Pro 32K" }]
    },
    { id: "tencent", kind: "vendor", name: "腾讯云混元", icon: "tencentcloud-color.svg", search: "tencent hunyuan tokenhub 腾讯 混元",
      base: "https://tokenhub.tencentmaas.com/v1",
      regions: [
        { id: "cn", name: "按量 · 中国", base: "https://tokenhub.tencentmaas.com/v1" },
        { id: "plan", name: "Token Plan", base: "https://tokenhub.tencentmaas.com/plan/v3", catalog: ["tc-code-latest", "hy4", "glm-5.4", "deepseek-v4.1-flash", "kimi-k3.1-pro"] },
        { id: "intl", name: "按量 · 国际", base: "https://tokenhub-intl.tencentmaas.com/v1" }
      ],
      catalog: [{ id: "hy4", name: "混元 HY4" }, { id: "hy4-flash", name: "混元 HY4 Flash" }, { id: "hunyuan-vision", name: "混元视觉" }]
    },
    { id: "baidu-qianfan", kind: "vendor", name: "百度千帆 · 文心", icon: "baiducloud-color.svg", search: "baidu ernie wenxin qianfan 百度 文心一言 千帆",
      base: "https://qianfan.baidubce.com/v2",
      regions: [
        { id: "api", name: "按量付费 v2", base: "https://qianfan.baidubce.com/v2" },
        { id: "personal", name: "Token Plan 个人", base: "https://qianfan.baidubce.com/v2/tokenplan/personal" },
        { id: "team", name: "Token Plan 企业", base: "https://qianfan.baidubce.com/v2/tokenplan/team" }
      ],
      catalog: [{ id: "ernie-4.5-turbo-vl", name: "文心 4.5 VL" }, { id: "qianfan-code-latest", name: "千帆代码" }, { id: "deepseek-v4.1-flash", name: "DeepSeek V4.1 Flash" }]
    },
    { id: "huaweicloud", kind: "vendor", name: "华为云 MaaS", icon: "huaweicloud-color.svg", search: "huawei modelarts pangu 华为 云 盘古",
      base: "https://api.modelarts-maas.com/openai/v1",
      regions: [
        { id: "api", name: "按量付费", base: "https://api.modelarts-maas.com/openai/v1" },
        { id: "plan", name: "Token Plan", base: "https://api.modelarts-maas.com/plan/v2" }
      ],
      catalog: [{ id: "deepseek-v4.1-flash", name: "DeepSeek V4.1 Flash" }, { id: "glm-5.3", name: "GLM-5.3" }, { id: "qwen3-235b", name: "Qwen3 235B" }]
    },
    { id: "deepseek", kind: "vendor", name: "DeepSeek", icon: "deepseek-color.svg", search: "深度求索",
      base: "https://api.deepseek.com/v1", catalog: [{ id: "deepseek-chat", name: "DeepSeek V3" }, { id: "deepseek-reasoner", name: "DeepSeek R1" }]
    },
    { id: "zhipu", kind: "vendor", name: "智谱 GLM", icon: "zhipu-color.svg", search: "zhipu bigmodel chatglm 智谱",
      base: "https://open.bigmodel.cn/api/paas/v4",
      regions: [{ id: "api", name: "按量付费", base: "https://open.bigmodel.cn/api/paas/v4" }, { id: "coding", name: "Coding Plan", base: "https://open.bigmodel.cn/api/coding/paas/v4" }],
      catalog: [{ id: "glm-4.6v", name: "GLM-4.6V" }, { id: "glm-4.5v", name: "GLM-4.5V" }, { id: "glm-5.3-flash", name: "GLM-5.3 Flash" }, { id: "glm-4.5-air", name: "GLM-4.5 Air" }]
    },
    { id: "zai", kind: "vendor", name: "Z.ai", icon: "zai.svg", search: "zhipu 智谱国际",
      base: "https://api.z.ai/api/paas/v4",
      regions: [{ id: "api", name: "Pay as you go", base: "https://api.z.ai/api/paas/v4" }, { id: "coding", name: "Coding Plan", base: "https://api.z.ai/api/coding/paas/v4" }],
      catalog: [{ id: "glm-4.6v", name: "GLM-4.6V" }, { id: "glm-5.3-flash", name: "GLM-5.3 Flash" }]
    },
    { id: "kimi", kind: "vendor", name: "Kimi（月之暗面）", icon: "kimi-color.svg", search: "moonshot 月之暗面 kimi",
      base: "https://api.moonshot.cn/v1",
      regions: [
        { id: "cn", name: "国内 (.cn)", base: "https://api.moonshot.cn/v1" },
        { id: "intl", name: "国际 (.ai)", base: "https://api.moonshot.ai/v1" },
        { id: "code", name: "Kimi Code 会员", base: "https://api.kimi.com/coding/v1" }
      ],
      catalog: [{ id: "kimi-k2.5", name: "Kimi K2.5" }, { id: "moonshot-v1-8k-vision-preview", name: "Kimi Vision" }]
    },
    { id: "minimax", kind: "vendor", name: "MiniMax", icon: "minimax-color.svg", search: "海螺 minimax",
      base: "https://api.minimaxi.com/v1",
      regions: [{ id: "cn", name: "国内 (.minimaxi.com)", base: "https://api.minimaxi.com/v1" }, { id: "intl", name: "国际 (.minimax.io)", base: "https://api.minimax.io/v1" }],
      catalog: [{ id: "MiniMax-M2.5", name: "MiniMax M2.5" }, { id: "MiniMax-VL-01", name: "MiniMax VL" }]
    },
    { id: "stepfun", kind: "vendor", name: "阶跃星辰 StepFun", icon: "stepfun-color.svg", search: "stepfun 阶跃星辰 跃问",
      base: "https://api.stepfun.com/v1",
      regions: [{ id: "api", name: "按量付费 (.com)", base: "https://api.stepfun.com/v1" }, { id: "plan", name: "Step Plan", base: "https://api.stepfun.com/step_plan/v1" }, { id: "intl", name: "国际 (.ai)", base: "https://api.stepfun.ai/v1" }],
      catalog: [{ id: "step-1o-turbo-vision", name: "Step-1o Vision" }, { id: "step-2-mini", name: "Step-2 Mini" }]
    },
    { id: "xiaomi", kind: "vendor", name: "小米 MiMo", icon: "mimocode.svg", search: "xiaomi mimo 小米",
      base: "https://api.xiaomimimo.com/v1",
      regions: [{ id: "api", name: "按量付费", base: "https://api.xiaomimimo.com/v1" }, { id: "plan", name: "Token Plan 中国", base: "https://token-plan-cn.xiaomimimo.com/v1" }],
      catalog: [{ id: "mimo-v2.6-pro", name: "MiMo V2.6 Pro" }, { id: "mimo-v2.6-flash", name: "MiMo V2.6 Flash" }]
    },
    { id: "longcat", kind: "vendor", name: "美团 LongCat", icon: "longcat.svg", search: "meituan longcat 美团", base: "https://api.longcat.chat/openai/v1", catalog: [{ id: "LongCat-Flash-Chat", name: "LongCat Flash" }] },
    { id: "teleai", kind: "vendor", name: "电信星辰 TeleAI", icon: "teleai-color.svg", search: "telecom teleai 天翼 中国电信", base: "https://api-maas.teleai.com.cn/v1", catalog: [{ id: "TeleChat3-438B-A24B", name: "TeleChat3 438B" }, { id: "Xing4.1-Preview", name: "星辰 4.1" }] },
    { id: "spark", kind: "vendor", name: "讯飞星火", icon: "spark-color.svg", search: "iflytek xunfei spark 科大讯飞", base: "https://spark-api-open.xf-yun.com/v1", catalog: [{ id: "4.0Ultra", name: "Spark 4.0 Ultra" }, { id: "generalv3.5", name: "Spark Max" }] },
    { id: "sensenova", kind: "vendor", name: "商汤日日新", icon: "sensenova-color.svg", search: "sensetime sensenova 商汤", base: "https://api.sensenova.cn/compatible-mode/v1", catalog: [{ id: "SenseNova-V6-Pro", name: "日日新 V6 Pro" }] },
    { id: "baichuan", kind: "vendor", name: "百川智能", icon: "baichuan-color.svg", search: "baichuan 百川", base: "https://api.baichuan-ai.com/v1", catalog: [{ id: "Baichuan4-Turbo", name: "Baichuan4 Turbo" }] },
    { id: "openai", kind: "vendor", name: "OpenAI", icon: "openai.svg", search: "chatgpt gpt", base: "https://api.openai.com/v1", catalog: [{ id: "gpt-4o", name: "GPT-4o" }, { id: "gpt-4o-mini", name: "GPT-4o mini" }, { id: "gpt-5", name: "GPT-5" }] },
    { id: "claude", kind: "vendor", name: "Anthropic", icon: "claude-color.svg", search: "claude", base: "https://api.anthropic.com/v1", catalog: [{ id: "claude-sonnet-4-5", name: "Claude Sonnet 4.5" }, { id: "claude-opus-4-5", name: "Claude Opus 4.5" }] },
    { id: "gemini", kind: "vendor", name: "Google Gemini", icon: "gemini-color.svg", search: "google gemini aistudio", base: "https://generativelanguage.googleapis.com/v1beta/openai", catalog: [{ id: "gemini-3.5-flash", name: "Gemini 3.5 Flash" }, { id: "gemini-3.1-pro", name: "Gemini 3.1 Pro" }] },
    { id: "vertex", kind: "vendor", name: "Google Vertex AI", icon: "vertexai-color.svg", search: "google cloud gcp vertex", base: "https://aiplatform.googleapis.com/v1/endpoints", catalog: [{ id: "gemini-3.5-flash", name: "Gemini 3.5 Flash" }, { id: "claude-sonnet-5-5", name: "Claude Sonnet 5.5" }] },
    { id: "xai", kind: "vendor", name: "xAI (Grok)", icon: "xai.svg", search: "grok xai", base: "https://api.x.ai/v1", catalog: [{ id: "grok-4", name: "Grok 4" }, { id: "grok-2-vision", name: "Grok Vision" }] },
    { id: "mistral", kind: "vendor", name: "Mistral", icon: "mistral-color.svg", search: "pixtral", base: "https://api.mistral.ai/v1", catalog: [{ id: "pixtral-large-latest", name: "Pixtral Large" }, { id: "mistral-large-latest", name: "Mistral Large" }] },
    { id: "groq", kind: "vendor", name: "Groq", icon: "groq.svg", search: "groq llama", base: "https://api.groq.com/openai/v1", catalog: [{ id: "llama-4-scout-17b-16e-instruct", name: "Llama 4 Scout" }] },
    { id: "meta", kind: "vendor", name: "Meta", icon: "meta-color.svg", search: "llama meta", base: "https://api.meta.ai/v1", catalog: [{ id: "Llama-4-Maverick-17B-128E", name: "Llama 4 Maverick" }] },
    { id: "azure", kind: "vendor", name: "Azure OpenAI", icon: "azure-color.svg", search: "microsoft azure openai 微软", base: "https://<resource>.openai.azure.com/openai/v1", catalog: [{ id: "gpt-4o", name: "gpt-4o 部署" }] },
    { id: "bedrock", kind: "vendor", name: "Amazon Bedrock", icon: "bedrock-color.svg", search: "aws amazon bedrock", base: "https://bedrock-runtime.us-east-1.amazonaws.com/openai/v1", catalog: [{ id: "global.anthropic.claude-sonnet-5-5", name: "Claude Sonnet 5.5" }] },
    { id: "cohere", kind: "vendor", name: "Cohere", icon: "cohere-color.svg", search: "command a", base: "https://api.cohere.ai/compatibility/v1", catalog: [{ id: "command-a-vision-07-2025", name: "Command A Vision" }] },

    { id: "openrouter", kind: "relay", name: "OpenRouter", icon: "openrouter-color.svg", search: "openrouter 中转", base: "https://openrouter.ai/api/v1", catalog: [{ id: "qwen/qwen2.5-vl-72b-instruct", name: "Qwen2.5-VL 72B" }, { id: "google/gemini-2.5-flash", name: "Gemini 2.5 Flash" }, { id: "deepseek/deepseek-chat", name: "DeepSeek Chat" }] },
    { id: "siliconcloud", kind: "relay", name: "硅基流动 SiliconFlow", icon: "siliconcloud-color.svg", search: "siliconflow guiji 硅基流动", base: "https://api.siliconflow.cn/v1", regions: [{ id: "cn", name: "国内 (.cn)", base: "https://api.siliconflow.cn/v1" }, { id: "intl", name: "国际 (.com)", base: "https://api.siliconflow.com/v1" }], catalog: [{ id: "Qwen/Qwen2.5-VL-72B-Instruct", name: "Qwen2.5-VL 72B" }, { id: "deepseek-ai/DeepSeek-V3", name: "DeepSeek-V3" }] },
    { id: "modelscope", kind: "relay", name: "魔搭 ModelScope", icon: "modelscope-color.svg", search: "alibaba modelscope moda 魔搭 阿里云", base: "https://api-inference.modelscope.cn/v1", catalog: [{ id: "Qwen/Qwen2.5-VL-72B-Instruct", name: "Qwen2.5-VL 72B" }, { id: "deepseek-ai/DeepSeek-R1", name: "DeepSeek-R1" }] },
    { id: "aihubmix", kind: "relay", name: "AiHubMix", icon: "aihubmix-color.svg", search: "aihubmix 中转", base: "https://aihubmix.com/v1", catalog: [{ id: "gpt-4o", name: "GPT-4o" }, { id: "gemini-2.5-flash", name: "Gemini 2.5 Flash" }] },
    { id: "302ai", kind: "relay", name: "302.AI", icon: "ai302-color.svg", search: "302.ai", base: "https://api.302.ai/v1", catalog: [{ id: "gpt-4o", name: "GPT-4o" }, { id: "claude-sonnet-4-5", name: "Claude Sonnet 4.5" }] },
    { id: "nvidia", kind: "relay", name: "NVIDIA NIM", icon: "nvidia-color.svg", search: "nvidia nim 英伟达", base: "https://integrate.api.nvidia.com/v1", catalog: [{ id: "meta/llama-3.2-90b-vision-instruct", name: "Llama 3.2 90B Vision" }] },
    { id: "together", kind: "relay", name: "Together AI", icon: "together-color.svg", search: "together", base: "https://api.together.xyz/v1", catalog: [{ id: "Qwen/Qwen2.5-VL-72B-Instruct", name: "Qwen2.5-VL 72B" }] },
    { id: "fireworks", kind: "relay", name: "Fireworks", icon: "fireworks-color.svg", search: "fireworks", base: "https://api.fireworks.ai/inference/v1", catalog: [{ id: "accounts/fireworks/models/qwen2p5-vl-32b-instruct", name: "Qwen2.5-VL 32B" }] },
    { id: "vercel", kind: "relay", name: "Vercel AI Gateway", icon: "vercel.svg", search: "vercel", base: "https://ai-gateway.vercel.sh/v1", catalog: [{ id: "google/gemini-2.5-flash", name: "Gemini 2.5 Flash" }] },
    { id: "nebius", kind: "relay", name: "Nebius", icon: "nebius.svg", search: "nebius", base: "https://api.tokenfactory.nebius.com/v1", catalog: [{ id: "Qwen/Qwen2.5-VL-72B-Instruct", name: "Qwen2.5-VL 72B" }] },
    { id: "cloudflare", kind: "relay", name: "Cloudflare Workers AI", icon: "cloudflare-color.svg", search: "cloudflare cf", base: "https://api.cloudflare.com/client/v4/accounts/<id>/ai/v1", catalog: [{ id: "@cf/meta/llama-3.2-11b-vision-instruct", name: "Llama 3.2 Vision" }] },
    { id: "ppio", kind: "relay", name: "PPIO 派欧云", icon: "ppio-color.svg", search: "ppio 派欧", base: "https://api.ppinfra.com/v3/openai", catalog: [{ id: "qwen/qwen2.5-vl-72b-instruct", name: "Qwen2.5-VL 72B" }] },
    { id: "burncloud", kind: "relay", name: "BurnCloud", icon: "burncloud-color.svg", search: "burncloud", base: "https://ai.burncloud.com/v1", catalog: [{ id: "claude-sonnet-4-5", name: "Claude Sonnet 4.5" }] },
    { id: "cherryin", kind: "relay", name: "CherryIN", icon: "cherryin-color.svg", search: "cherryin", base: "https://open.cherryin.ai/v1", catalog: [{ id: "deepseek-chat", name: "DeepSeek Chat" }] },
    { id: "pipellm", kind: "relay", name: "PipeLLM", icon: "pipellm-color.svg", search: "pipellm", base: "https://api.pipellm.ai/openai/v1", catalog: [{ id: "gpt-4o", name: "GPT-4o" }] },
    { id: "gmicloud", kind: "relay", name: "GMI Cloud", icon: "gmicloud.svg", search: "gmicloud", base: "https://api.gmi-serving.com/v1", catalog: [{ id: "deepseek-ai/DeepSeek-V3", name: "DeepSeek V3" }] },
    { id: "deepinfra", kind: "relay", name: "DeepInfra", icon: "deepinfra-color.svg", search: "deepinfra", base: "https://api.deepinfra.com/v1/openai", catalog: [{ id: "Qwen/Qwen2.5-VL-32B-Instruct", name: "Qwen2.5-VL 32B" }] },
    { id: "novita", kind: "relay", name: "Novita AI", icon: "novita-color.svg", search: "novita", base: "https://api.novita.ai/v3/openai", catalog: [{ id: "qwen/qwen2.5-vl-72b-instruct", name: "Qwen2.5-VL 72B" }] },
    { id: "newapi", kind: "relay", name: "New API（自建中转）", icon: "newapi-color.svg", search: "newapi oneapi new-api 自建 中转", base: "https://your-newapi.example.com/v1", catalog: [{ id: "gpt-4o", name: "GPT-4o" }, { id: "deepseek-chat", name: "DeepSeek" }] },

    { id: "magpie", kind: "local", name: "Magpie（本机网关）", icon: "magpie.png", search: "magpie 本机 网关", base: "http://127.0.0.1:3425/v1", managed: true, catalog: [{ id: "auto/qwen3.5-vl-plus", name: "auto/qwen3.5-vl-plus" }, { id: "auto/deepseek-v4.1-flash", name: "auto/deepseek-v4.1-flash" }, { id: "auto/glm-5.3-flash", name: "auto/glm-5.3-flash" }, { id: "auto/gemini-2.5-flash", name: "auto/gemini-2.5-flash" }] },
    { id: "ollama", kind: "local", name: "Ollama", icon: "ollama.svg", search: "ollama local 本地", base: "http://localhost:11434/v1", catalog: [{ id: "qwen2.5vl:7b", name: "qwen2.5vl:7b" }, { id: "minicpm-v:8b", name: "minicpm-v:8b" }, { id: "qwen3:8b", name: "qwen3:8b" }] },
    { id: "lmstudio", kind: "local", name: "LM Studio", icon: "lmstudio.svg", search: "lmstudio local 本地", base: "http://localhost:1234/v1", catalog: [{ id: "qwen2.5-vl-7b-instruct", name: "Qwen2.5-VL 7B" }, { id: "gemma-3-12b-it", name: "Gemma 3 12B" }] },
    { id: "omlx", kind: "local", name: "oMLX", icon: "omlx.svg", search: "omlx apple silicon mlx", base: "http://localhost:8000/v1", catalog: [{ id: "mlx-community/Qwen2.5-VL-7B", name: "Qwen2.5-VL 7B MLX" }] },
    { id: "mlxserve", kind: "local", name: "MLX-Serve", icon: "mlx-serve.png", search: "mlx serve", base: "http://localhost:11234/v1", catalog: [{ id: "Qwen2.5-VL-7B-4bit", name: "Qwen2.5-VL 7B" }] },
    { id: "llamacpp", kind: "local", name: "llama.cpp", icon: "llamacpp.svg", search: "llama.cpp llamacpp gguf", base: "http://localhost:9931/v1", catalog: [{ id: "local-gguf-vision", name: "llama-server GGUF" }] },
    { id: "gpustack", kind: "local", name: "GPUStack", icon: "gpustack.png", search: "gpustack", base: "http://localhost/v1", catalog: [{ id: "qwen2.5-vl-72b", name: "Qwen2.5-VL 72B" }] },
    { id: "vllm", kind: "local", name: "vLLM", icon: "vllm-color.svg", search: "vllm 本地部署", base: "http://127.0.0.1:8000/v1", catalog: [{ id: "Qwen/Qwen2.5-VL-7B-Instruct", name: "Qwen2.5-VL 7B" }] },
    { id: "ccswitch", kind: "local", name: "CC Switch（本机）", icon: "app-cc-switch.png", search: "cc switch 本机", base: "http://127.0.0.1:15721/v1", catalog: [{ id: "local-default", name: "local-default" }] }
  ];
  global.MEFinderVisionPresets = Object.freeze(PRESETS);
}(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this)));
