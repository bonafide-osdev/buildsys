# gdc reads this when it links. (libgphobos.a is libd, and dso.o tells that about the program)
%rename lib liborig_gdc_renamed
*lib: %{nophoboslib: ; :dso.o%s} %(liborig_gdc_renamed)
