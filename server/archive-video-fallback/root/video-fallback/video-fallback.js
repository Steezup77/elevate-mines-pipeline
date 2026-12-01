require("dotenv").config();
const axios = require("axios");

const providers = [];

if (process.env.GOOGLE_API_KEY) {
  providers.push({
    name: "Google Veo",
    call: async (prompt) => {
      const startUrl = "https://generativelanguage.googleapis.com/v1beta/models/veo-3.1-generate-preview:predictLongRunning?key=" + process.env.GOOGLE_API_KEY;
      const start = await axios.post(startUrl, { instances: [{ prompt: prompt }] });
      const opName = start.data.name;
      let done = false;
      let result;
      while (done === false) {
        await new Promise((r) => setTimeout(r, 8000));
        const pollUrl = "https://generativelanguage.googleapis.com/v1beta/" + opName + "?key=" + process.env.GOOGLE_API_KEY;
        const poll = await axios.get(pollUrl);
        done = poll.data.done;
        result = poll.data;
      }
      if (result.error) throw new Error(JSON.stringify(result.error));
      const video = result.response.generateVideoResponse.generatedSamples[0].video;
      return video.uri || video;
    }
  });
}

if (process.env.RUNWAY_API_KEY) {
  providers.push({
    name: "Runway",
    call: async (prompt) => {
      const res = await axios.post(
        "https://api.dev.runwayml.com/v1/image_to_video",
        { promptText: prompt, model: "gen4_turbo" },
        { headers: { Authorization: "Bearer " + process.env.RUNWAY_API_KEY, "X-Runway-Version": "2024-11-06" } }
      );
      return res.data;
    }
  });
}

if (process.env.REPLICATE_API_TOKEN) {
  providers.push({
    name: "Replicate",
    call: async (prompt) => {
      const model = process.env.REPLICATE_VIDEO_MODEL || "tencent/hunyuan-video";
      const start = await axios.post(
        "https://api.replicate.com/v1/models/" + model + "/predictions",
        { input: { prompt: prompt } },
        { headers: { Authorization: "Bearer " + process.env.REPLICATE_API_TOKEN, "Prefer": "wait" } }
      );
      let result = start.data;
      while (result.status !== "succeeded" && result.status !== "failed") {
        await new Promise((r) => setTimeout(r, 5000));
        const poll = await axios.get(result.urls.get, { headers: { Authorization: "Bearer " + process.env.REPLICATE_API_TOKEN } });
        result = poll.data;
      }
      if (result.status === "failed") throw new Error("Replicate job failed: " + JSON.stringify(result.error));
      return result.output;
    }
  });
}

if (process.env.FAL_API_KEY) {
  providers.push({
    name: "fal.ai",
    call: async (prompt) => {
      const endpoint = process.env.FAL_VIDEO_ENDPOINT || "fal-ai/vidu/q1/text-to-video";
      const res = await axios.post("https://fal.run/" + endpoint, { prompt: prompt }, { headers: { Authorization: "Key " + process.env.FAL_API_KEY } });
      return res.data.video ? res.data.video.url : res.data;
    }
  });
}

if (process.env.SEGMIND_API_KEY) {
  providers.push({
    name: "Segmind",
    call: async (prompt) => {
      const res = await axios.post(
        process.env.SEGMIND_VIDEO_ENDPOINT || "https://api.segmind.com/v1/REPLACE_WITH_VIDEO_MODEL_SLUG",
        { prompt: prompt },
        { headers: { "x-api-key": process.env.SEGMIND_API_KEY } }
      );
      return res.data;
    }
  });
}

if (process.env.DEEPINFRA_API_KEY) {
  providers.push({
    name: "DeepInfra",
    call: async (prompt) => {
      const res = await axios.post(
        process.env.DEEPINFRA_VIDEO_ENDPOINT || "https://api.deepinfra.com/v1/inference/REPLACE_WITH_VIDEO_MODEL_PATH",
        { input: { prompt: prompt } },
        { headers: { Authorization: "Bearer " + process.env.DEEPINFRA_API_KEY } }
      );
      return res.data;
    }
  });
}

if (process.env.LUMA_API_KEY) {
  providers.push({
    name: "Luma AI",
    call: async (prompt) => {
      const start = await axios.post("https://api.lumalabs.ai/dream-machine/v1/generations", { prompt: prompt }, { headers: { Authorization: "Bearer " + process.env.LUMA_API_KEY } });
      let result = start.data;
      while (result.state !== "completed" && result.state !== "failed") {
        await new Promise((r) => setTimeout(r, 5000));
        const poll = await axios.get("https://api.lumalabs.ai/dream-machine/v1/generations/" + result.id, { headers: { Authorization: "Bearer " + process.env.LUMA_API_KEY } });
        result = poll.data;
      }
      if (result.state === "failed") throw new Error("Luma job failed");
      return result.assets.video;
    }
  });
}

if (process.env.MINIMAX_API_KEY) {
  providers.push({
    name: "MiniMax",
    call: async (prompt) => {
      const res = await axios.post("https://api.minimaxi.com/v1/video_generation", { prompt: prompt, model: "video-01" }, { headers: { Authorization: "Bearer " + process.env.MINIMAX_API_KEY } });
      return res.data;
    }
  });
}

if (process.env.KLING_API_KEY) {
  providers.push({
    name: "Kling AI",
    call: async (prompt) => {
      const res = await axios.post("https://api.klingai.com/v1/videos/text2video", { prompt: prompt }, { headers: { Authorization: "Bearer " + process.env.KLING_API_KEY } });
      return res.data;
    }
  });
}

if (process.env.PIXVERSE_API_KEY) {
  providers.push({
    name: "PixVerse",
    call: async (prompt) => {
      const res = await axios.post("https://openapi.pixverse.ai/v1/video/generate", { prompt: prompt }, { headers: { Authorization: "Bearer " + process.env.PIXVERSE_API_KEY } });
      return res.data;
    }
  });
}

if (process.env.VIDU_API_KEY) {
  providers.push({
    name: "Vidu",
    call: async (prompt) => {
      const res = await axios.post("https://api.vidu.com/ent/v2/text2video", { prompt: prompt }, { headers: { Authorization: "Bearer " + process.env.VIDU_API_KEY } });
      return res.data;
    }
  });
}

if (process.env.STABILITY_API_KEY) {
  providers.push({
    name: "Stability AI",
    call: async (prompt) => {
      const res = await axios.post("https://api.stability.ai/v2beta/image-to-video", { prompt: prompt }, { headers: { Authorization: "Bearer " + process.env.STABILITY_API_KEY } });
      return res.data;
    }
  });
}

async function generateWithFallback(prompt) {
  console.log("Fallback chain has " + providers.length + " providers loaded.");
  for (const provider of providers) {
    try {
      console.log("Trying " + provider.name + "...");
      const result = await provider.call(prompt);
      console.log(provider.name + " succeeded");
      return { provider: provider.name, result: result };
    } catch (err) {
      const reason = (err.response && err.response.status) || err.message;
      console.log(provider.name + " failed (" + reason + "), moving to next...");
    }
  }
  throw new Error("All video providers failed or hit their limits.");
}

const prompt = process.argv[2] || "low angle cinematic shot of a football stadium at dusk";
generateWithFallback(prompt)
  .then((r) => console.log("DONE: " + JSON.stringify(r)))
  .catch((err) => console.error(err.message));
