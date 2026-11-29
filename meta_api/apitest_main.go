// Owner 29 Nov 2026: direct (no browser) Meta AI text test - tiny CLI around the MIT-licensed metaai-go client
// (github.com/compnew2006/MetaAI-Free-Hermes-Agent, pinned commit 182b6b0653cb06a9dbf075fe768e04b1f62140e8).
// The workflow copies this file to metaai-go/cmd/apitest/main.go and builds it there.
//
// One process = one prompt:
//   stdin  : {"text": "...", "thinking": true|false|null, "timeout_s": 600}
//   env    : META_API_COOKIES = path of a JSON {name: value} file (meta.ai cookies only, runner /tmp)
//            META_AI_ACCESS_TOKEN = the ecto1 token (scraped by meta_api_worker.py), META_API_UA = browser UA
//   stdout : one JSON line {"ok", "text", "conv_id", "t_first", "t_total", "chunks", "mode_set", "err"}
// It never prints cookies or the token; error strings are scrubbed of "ecto1:..." and "Authorization=...".
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"regexp"
	"time"

	"github.com/smart-studio/metaai-go"
	"github.com/smart-studio/metaai-go/internal/uuid"
)

type in struct {
	Text     string `json:"text"`
	Thinking *bool  `json:"thinking"`
	Timeout  int    `json:"timeout_s"`
}

type out struct {
	OK      bool    `json:"ok"`
	Text    string  `json:"text"`
	ConvID  string  `json:"conv_id"`
	TFirst  float64 `json:"t_first"`
	TTotal  float64 `json:"t_total"`
	Chunks  int     `json:"chunks"`
	ModeSet string  `json:"mode_set,omitempty"`
	Err     string  `json:"err,omitempty"`
}

var scrub = regexp.MustCompile(`(?i)(ecto1:[A-Za-z0-9_-]+|Authorization=[^&\s"]+|ecto_1_sess=[^;\s"]+|datr=[^;\s"]+)`)

func clean(err error) string {
	if err == nil {
		return ""
	}
	s := scrub.ReplaceAllString(err.Error(), "[redacted]")
	if len(s) > 400 {
		s = s[:400]
	}
	return s
}

func emit(o out) {
	b, _ := json.Marshal(o)
	fmt.Println(string(b))
}

func main() {
	var req in
	raw, _ := io.ReadAll(os.Stdin)
	if err := json.Unmarshal(raw, &req); err != nil || req.Text == "" {
		emit(out{Err: "bad input"})
		os.Exit(2)
	}
	if req.Timeout <= 0 {
		req.Timeout = 600
	}
	cookies := map[string]string{}
	if b, err := os.ReadFile(os.Getenv("META_API_COOKIES")); err == nil {
		_ = json.Unmarshal(b, &cookies)
	}
	opts := []metaai.Option{metaai.WithDotEnv(false, ""), metaai.WithCookies(cookies), metaai.WithHTTPTimeout(60 * time.Second)}
	if ua := os.Getenv("META_API_UA"); ua != "" {
		opts = append(opts, metaai.WithUserAgent(ua))
	}
	c, err := metaai.NewClient(opts...)
	if err != nil {
		emit(out{Err: "client: " + clean(err)})
		os.Exit(1)
	}
	ctx, cancel := context.WithTimeout(context.Background(), time.Duration(req.Timeout)*time.Second)
	defer cancel()
	if err := c.EnsureAccessToken(ctx); err != nil {
		emit(out{Err: "token: " + clean(err)})
		os.Exit(1)
	}
	conv := uuid.V4()
	o := out{ConvID: conv}
	if req.Thinking != nil { // best effort: the browser's mode-setter mutation on the new conversation id
		if err := c.RegisterConversation(ctx, conv); err != nil {
			o.ModeSet = "register failed: " + clean(err)
		} else if err := c.SetConversationMode(ctx, conv, *req.Thinking); err != nil {
			o.ModeSet = "mode failed: " + clean(err)
		} else if *req.Thinking {
			o.ModeSet = "think_hard"
		} else {
			o.ModeSet = "fast"
		}
	}
	t0 := time.Now()
	ch := c.StreamChat(ctx, req.Text, &metaai.ChatOptions{ConversationID: conv, NewConversation: true})
	text := ""
	for chunk := range ch {
		if chunk.Err != nil {
			o.Err = clean(chunk.Err)
			break
		}
		if chunk.Text != "" {
			if o.Chunks == 0 {
				o.TFirst = time.Since(t0).Seconds()
			}
			o.Chunks++
			text += chunk.Text
		}
	}
	o.TTotal = time.Since(t0).Seconds()
	o.Text = text
	o.OK = text != "" && o.Err == ""
	if text == "" && o.Err == "" {
		o.Err = "no response text"
	}
	emit(o)
}
