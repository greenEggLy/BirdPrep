// Small Windows GUI launcher. The app's writable data lives outside this runtime.
package main

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	_ "embed"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
	"unsafe"
)

//go:embed payload.zip
var payload []byte

func extract(dir string) error {
	reader, err := zip.NewReader(bytes.NewReader(payload), int64(len(payload)))
	if err != nil {
		return err
	}
	for _, f := range reader.File {
		if !filepath.IsLocal(f.Name) {
			return fmt.Errorf("无效的内置路径")
		}
		name := filepath.Join(dir, f.Name)
		if err = os.MkdirAll(filepath.Dir(name), 0700); err != nil {
			return err
		}
		in, err := f.Open()
		if err != nil {
			return err
		}
		out, err := os.OpenFile(name, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
		if err != nil {
			in.Close()
			return err
		}
		_, err = io.Copy(out, in)
		in.Close()
		closeErr := out.Close()
		if err != nil {
			return err
		}
		if closeErr != nil {
			return closeErr
		}
	}
	return nil
}

func launch() error {
	home := os.Getenv("LOCALAPPDATA")
	if home == "" {
		return fmt.Errorf("找不到用户的本地应用目录")
	}
	root := filepath.Join(home, "YuXi", "runtime")
	if err := os.MkdirAll(root, 0700); err != nil {
		return err
	}
	dir := filepath.Join(root, fmt.Sprintf("%x", sha256.Sum256(payload))[:20])
	exe := filepath.Join(dir, "pythonw.exe")
	if _, err := os.Stat(exe); os.IsNotExist(err) {
		temp, err := os.MkdirTemp(root, "setup-")
		if err != nil {
			return err
		}
		defer os.RemoveAll(temp)
		if err = extract(temp); err != nil {
			return err
		}
		if err = os.Rename(temp, dir); err != nil {
			if _, check := os.Stat(exe); check != nil {
				return err
			}
		}
	}
	cmd := exec.Command(exe, "-X", "utf8", "-B", filepath.Join(dir, "desktop.py"))
	cmd.Dir = dir
	return cmd.Run()
}

func main() {
	if err := launch(); err != nil {
		text, _ := syscall.UTF16PtrFromString("无法启动羽习。请检查本机 8766 端口和应用目录。\r\n" + err.Error())
		title, _ := syscall.UTF16PtrFromString("羽习")
		syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(text)), uintptr(unsafe.Pointer(title)), 16)
	}
}
