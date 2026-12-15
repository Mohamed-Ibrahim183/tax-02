$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$synthType = [Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
$streamType = [Windows.Media.SpeechSynthesis.SpeechSynthesisStream,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
$asStreamTask = $asTask.MakeGenericMethod($streamType)
$synth = $synthType::new()
$voices = @{
    ar = $synthType::AllVoices | Where-Object { $_.Language -eq 'ar-EG' } | Select-Object -First 1
    en = $synthType::AllVoices | Where-Object { $_.Language -eq 'en-US' } | Select-Object -First 1
}
try {
    while ($null -ne ($line = [Console]::ReadLine())) {
        $request = $line | ConvertFrom-Json
        if (!$voices[$request.lang]) { throw "No installed Windows speech voice for $($request.lang)" }
        $synth.Voice = $voices[$request.lang]
        $operation = $synth.SynthesizeTextToStreamAsync($request.text)
        $task = $asStreamTask.Invoke($null, @($operation))
        $task.Wait()
        $wave = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($task.Result)
        $stream = [System.IO.MemoryStream]::new()
        try {
            $wave.CopyTo($stream)
            [Console]::WriteLine([Convert]::ToBase64String($stream.ToArray()))
        } finally {
            $wave.Dispose()
            $stream.Dispose()
        }
    }
} finally {
    $synth.Dispose()
}
