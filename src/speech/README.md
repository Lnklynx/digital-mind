# 语音识别 API 使用指南

## 概述

使用最新的 **Qwen3 ASR Flash** 模型，提供快速、准确的语音识别服务。

### 模型特点
- ⚡ **极速响应**：~1秒延迟
- 🌍 **多语言支持**：自动识别中英文等多种语言
- 🎯 **高准确率**：97%+ 识别准确率
- 🔄 **向后兼容**：支持旧版 Paraformer 模型

### 支持的模型
- `qwen3-asr-flash` (推荐)：新一代实时识别，速度快
- `qwen3-asr-standard`：标准识别，准确率更高
- `paraformer-8k-v2`：旧版模型，8kHz 采样率
- `paraformer-v2`：旧版模型，16kHz 采样率

## 推荐流程：前端上传 OSS + URL 识别

### 优势
- ✅ 前端直接上传到 OSS，不占用后端带宽
- ✅ 使用公网 URL，识别速度更快
- ✅ 音频文件可以复用，不需要重复上传
- ✅ 支持大文件上传

### 步骤

#### 1. 获取预签名上传 URL

```http
POST /api/speech/presign-upload
Content-Type: application/json

{
  "filename": "recording.wav",
  "content_type": "audio/wav"
}
```

**响应示例：**
```json
{
  "code": 0,
  "message": "success",
  "data": {
    "upload_url": "https://aether-resource.oss-cn-hangzhou.aliyuncs.com/audio/xxx.wav?signature=...",
    "storage_key": "1/abc123.wav",
    "public_url": "https://aether-resource.oss-cn-hangzhou.aliyuncs.com/1/abc123.wav",
    "expires_in": 3600
  }
}
```

#### 2. 前端直接上传音频到 OSS

```javascript
// 使用 upload_url 上传音频文件
const response = await fetch(uploadUrl, {
  method: 'PUT',
  body: audioBlob,
  headers: {
    'Content-Type': 'audio/wav'
  }
});

if (response.ok) {
  console.log('上传成功');
}
```

#### 3. 使用公网 URL 进行语音识别

```http
POST /api/speech/transcribe-from-url
Content-Type: application/json

{
  "audio_url": "https://aether-resource.oss-cn-hangzhou.aliyuncs.com/1/abc123.wav",
  "language": "zh"
}
```

**响应示例：**
```json
{
  "code": 0,
  "message": "success",
  "data": {
    "text": "你好，这是语音识别的结果"
  }
}
```

### 前端完整示例

```javascript
// 录音完成后的处理
async function transcribeAudio(audioBlob) {
  try {
    // 1. 获取预签名上传 URL
    const presignResponse = await fetch('/api/speech/presign-upload', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        filename: `recording_${Date.now()}.wav`,
        content_type: 'audio/wav'
      })
    });

    const { data } = await presignResponse.json();
    const { upload_url, public_url } = data;

    // 2. 直接上传到 OSS
    await fetch(upload_url, {
      method: 'PUT',
      body: audioBlob,
      headers: { 'Content-Type': 'audio/wav' }
    });

    // 3. 调用语音识别
    const transcribeResponse = await fetch('/api/speech/transcribe-from-url', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        audio_url: public_url,
        language: 'zh'
      })
    });

    const result = await transcribeResponse.json();
    console.log('识别结果:', result.data.text);

    return result.data.text;
  } catch (error) {
    console.error('语音识别失败:', error);
    throw error;
  }
}
```

## 备用方案：直接上传音频文件

适用于快速测试或小文件场景。

```http
POST /api/speech/transcribe
Content-Type: multipart/form-data

file: [音频文件]
language: zh (可选)
```

**响应示例：**
```json
{
  "code": 0,
  "message": "success",
  "data": {
    "text": "识别的文本内容"
  }
}
```

### 前端示例（FormData）

```javascript
async function transcribeAudioDirect(audioBlob) {
  const formData = new FormData();
  formData.append('file', audioBlob, 'recording.wav');
  formData.append('language', 'zh');

  const response = await fetch('/api/speech/transcribe', {
    method: 'POST',
    body: formData
  });

  const result = await response.json();
  return result.data.text;
}
```

## API 参数说明

### 语言代码
- `zh`: 中文
- `en`: 英文
- 更多语言支持请参考 [DashScope 文档](https://help.aliyun.com/zh/dashscope/)

### 支持的音频格式
- WAV
- MP3
- PCM
- OPUS
- FLAC

### 音频要求
- 采样率：8kHz 或 16kHz（推荐 16kHz）
- 单声道或立体声
- 建议时长：小于 5 分钟

## 错误处理

### 常见错误

**1. 音频 URL 不可访问**
```json
{
  "code": 50001,
  "message": "ASR task failed: task_id=xxx",
  "data": null
}
```
解决方案：确保 OSS bucket 为公共读权限，或使用预签名 URL

**2. 音频格式不支持**
```json
{
  "code": 50002,
  "message": "ASR error: Unsupported audio format",
  "data": null
}
```
解决方案：转换为支持的格式（WAV/MP3）

**3. 文件过大**
```json
{
  "code": 50003,
  "message": "File size exceeds limit",
  "data": null
}
```
解决方案：压缩音频或分段识别

## 最佳实践

1. **生产环境使用 OSS URL 方式**
   - 减少后端负载
   - 提高识别速度
   - 支持音频文件复用

2. **音频预处理**
   - 降噪处理
   - 音量归一化
   - 转换为 16kHz 采样率

3. **错误重试**
   - 网络错误：自动重试 3 次
   - 识别失败：检查音频质量

4. **性能优化**
   - 使用 Web Worker 处理音频
   - 流式录音，边录边上传
   - 显示上传/识别进度

## 监控与日志

后端会记录以下信息：
- 识别请求时间
- 音频 URL/大小
- 识别结果
- 错误信息

可通过日志追踪识别性能和问题。
