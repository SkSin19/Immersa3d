@echo off
rem Rebuilds "KB West Walk Showcase.exe" in the repo root. Uses the C# compiler that ships with Windows (.NET Framework 4).
cd /d "%~dp0"
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" -nologo -target:winexe -win32icon:kb.ico -r:System.Windows.Forms.dll -r:System.Management.dll -out:"..\KB West Walk Showcase.exe" KBShowcase.cs
