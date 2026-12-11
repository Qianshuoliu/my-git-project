@echo off
set "JAVA_HOME=C:\Program Files\Eclipse Adoptium\jdk-17.0.20.101-hotspot"
set "JMETER_HOME=C:\Users\Liuqsh21\apache-jmeter-5.6.3"
set "PATH=%JMETER_HOME%\bin;%JAVA_HOME%\bin;%PATH%"
echo ============================================
echo  Starting Apache JMeter 5.6.3 (GUI) ...
echo ============================================
echo  Open test plan: File - Open  (test-work\07-jmeter\)
start "Apache JMeter" "%JMETER_HOME%\bin\jmeter.bat"
